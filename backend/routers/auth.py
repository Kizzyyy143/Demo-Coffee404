import os
import re
import secrets
import hmac
import hashlib
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request as UrlRequest, urlopen
import jwt as jose_jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_, update
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone

from database import get_db
import models
import schemas
from auth import (
    verify_password,
    get_password_hash,
    create_access_token,
    get_current_user,
    ACCESS_TOKEN_EXPIRE_MINUTES,
    validate_strong_password,
    REFRESH_TOKEN_EXPIRE_DAYS,
    JWT_ALGORITHM,
    JWT_SECRET_KEY,
    revoke_user_sessions,
)
from email_service import send_email_otp

router = APIRouter(prefix="/auth", tags=["Authentication"])
OTP_LIFETIME = timedelta(minutes=5)
OTP_RESEND_COOLDOWN = timedelta(seconds=60)
OTP_MAX_ATTEMPTS = 5
LOGIN_FAILURE_LIMIT = 8
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_LOCKOUT = timedelta(minutes=15)
_DUMMY_LOGIN_HASH = get_password_hash("NotARealCoffeeWebPassword123")


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _otp_attributes(purpose: str):
    prefix = "email_verification" if purpose == "verify" else "password_reset"
    return (
        f"{prefix}_code_hash",
        f"{prefix}_expires_at",
        f"{prefix}_last_sent_at",
        f"{prefix}_attempts",
    )


def _otp_hash(user: models.User, purpose: str, code: str) -> str:
    message = f"coffee-404:{purpose}:{user.email.lower()}:{code}".encode("utf-8")
    pepper = os.getenv("OTP_HASH_SECRET")
    if not pepper or len(pepper.encode("utf-8")) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Email verification is not configured yet")
    return hmac.new(pepper.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _issue_email_otp(user: models.User, purpose: str, db: Session):
    hash_attr, expires_attr, sent_attr, attempts_attr = _otp_attributes(purpose)
    now = _utc_now()
    last_sent = getattr(user, sent_attr)
    if last_sent and now - last_sent < OTP_RESEND_COOLDOWN:
        retry_after = max(1, int((OTP_RESEND_COOLDOWN - (now - last_sent)).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {retry_after} seconds before requesting another code",
            headers={"Retry-After": str(retry_after)},
        )

    code = f"{secrets.randbelow(1_000_000):06d}"
    last_sent_column = getattr(models.User, sent_attr)
    changed = db.execute(
        update(models.User)
        .where(
            models.User.id == user.id,
            or_(last_sent_column.is_(None), last_sent_column <= now - OTP_RESEND_COOLDOWN),
        )
        .values({
            hash_attr: _otp_hash(user, purpose, code),
            expires_attr: now + OTP_LIFETIME,
            sent_attr: now,
            attempts_attr: 0,
        })
    )
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Please wait before requesting another code")
    db.commit()
    db.refresh(user)
    try:
        send_email_otp(user.email, code, purpose)
    except Exception as error:
        setattr(user, hash_attr, None)
        setattr(user, expires_attr, None)
        setattr(user, sent_attr, None)
        setattr(user, attempts_attr, 0)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="We could not send the email right now. Please try again shortly.",
        ) from error


def _verify_email_otp(user: models.User, purpose: str, code: str, db: Session):
    hash_attr, expires_attr, _sent_attr, attempts_attr = _otp_attributes(purpose)
    stored_hash = getattr(user, hash_attr)
    expires_at = getattr(user, expires_attr)
    attempts = getattr(user, attempts_attr) or 0
    if not stored_hash or not expires_at or expires_at <= _utc_now() or attempts >= OTP_MAX_ATTEMPTS:
        setattr(user, hash_attr, None)
        setattr(user, expires_attr, None)
        setattr(user, attempts_attr, 0)
        db.commit()
        return False
    if not hmac.compare_digest(stored_hash, _otp_hash(user, purpose, code)):
        attempts += 1
        setattr(user, attempts_attr, attempts)
        if attempts >= OTP_MAX_ATTEMPTS:
            setattr(user, hash_attr, None)
            setattr(user, expires_attr, None)
        db.commit()
        return False
    return True


def _clear_otp(user: models.User, purpose: str):
    hash_attr, expires_attr, _sent_attr, attempts_attr = _otp_attributes(purpose)
    setattr(user, hash_attr, None)
    setattr(user, expires_attr, None)
    setattr(user, attempts_attr, 0)


def _refresh_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _token_pair(user: models.User, session_id: str, refresh_token: str):
    access_token = create_access_token(
        data={"sub": user.username, "role": user.role, "sid": session_id, "typ": "access"},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone,
        "profile_picture_url": user.profile_picture_url,
        "email_verified": user.email_verified,
        "is_active": user.is_active,
        "permissions": sorted(user.permissions),
        "must_change_password": user.must_change_password,
    }


def _issue_login_token(user: models.User, db: Session, request: Request | None = None):
    now = _utc_now()
    session_id = secrets.token_urlsafe(32)
    refresh_expires = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    refresh_token = jose_jwt.encode(
        {"sub": user.username, "sid": session_id, "typ": "refresh", "jti": secrets.token_urlsafe(16), "exp": refresh_expires, "iat": now},
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )
    db.add(models.AuthSession(
        id=session_id,
        user_id=user.id,
        refresh_token_hash=_refresh_hash(refresh_token),
        expires_at=refresh_expires,
        ip_address=request.client.host if request and request.client else None,
        user_agent=(request.headers.get("user-agent", "")[:255] or None) if request else None,
    ))
    db.commit()
    return _token_pair(user, session_id, refresh_token)


def _decode_refresh_token(token: str):
    try:
        payload = jose_jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM], options={"require": ["exp", "iat", "sub", "sid", "typ", "jti"]})
    except jose_jwt.PyJWTError as error:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired") from error
    if payload.get("typ") != "refresh" or not isinstance(payload.get("sid"), str):
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")
    return payload


def _login_throttle_key(identifier: str, request: Request | None) -> str:
    remote_host = request.client.host if request and request.client else "unknown"
    material = f"{remote_host}:{identifier.strip().casefold()}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def _check_login_throttle(db: Session, key: str):
    now = _utc_now()
    record = db.query(models.LoginThrottle).filter(models.LoginThrottle.key == key).first()
    if record and record.blocked_until and record.blocked_until > now:
        retry = max(1, int((record.blocked_until - now).total_seconds()))
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.", headers={"Retry-After": str(retry)})
    if record and now - record.window_started_at > LOGIN_WINDOW:
        record.failures = 0
        record.window_started_at = now
        record.blocked_until = None
        db.commit()


def _record_login_failure(db: Session, key: str):
    now = _utc_now()
    record = db.query(models.LoginThrottle).filter(models.LoginThrottle.key == key).with_for_update().first()
    if record is None:
        record = models.LoginThrottle(key=key, failures=1, window_started_at=now)
        db.add(record)
    elif now - record.window_started_at > LOGIN_WINDOW:
        record.failures = 1
        record.window_started_at = now
        record.blocked_until = None
    else:
        record.failures += 1
    if record.failures >= LOGIN_FAILURE_LIMIT:
        record.blocked_until = now + LOGIN_LOCKOUT
    db.commit()


def _clear_login_failures(db: Session, key: str):
    db.query(models.LoginThrottle).filter(models.LoginThrottle.key == key).delete(synchronize_session=False)
    db.commit()


def _verified_social_claims(provider: str, identity_token: str):
    provider_config = {
        "google": {
            "client_id": os.getenv("GOOGLE_CLIENT_ID"),
            "jwks_url": "https://www.googleapis.com/oauth2/v3/certs",
            "issuers": {"accounts.google.com", "https://accounts.google.com"},
        },
        "apple": {
            "client_id": os.getenv("APPLE_CLIENT_ID"),
            "jwks_url": "https://appleid.apple.com/auth/keys",
            "issuers": {"https://appleid.apple.com"},
        },
    }
    config = provider_config[provider]
    if not config["client_id"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{provider.title()} sign-in is not configured yet",
        )

    try:
        signing_key = jose_jwt.PyJWKClient(config["jwks_url"]).get_signing_key_from_jwt(identity_token).key
        claims = jose_jwt.decode(
            identity_token,
            signing_key,
            algorithms=["RS256"],
            audience=config["client_id"],
            options={"verify_iss": False},
        )
    except jose_jwt.PyJWTError as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not verify provider identity") from error
    except Exception as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Could not reach the identity provider") from error

    if claims.get("iss") not in config["issuers"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid identity token issuer")
    email = (claims.get("email") or "").strip().lower()
    email_verified = claims.get("email_verified") in (True, "true", "True", 1)
    subject = claims.get("sub")
    if not subject or (provider == "google" and (not email or not email_verified)) or (provider != "google" and email and not email_verified):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The provider must return a verified email address")
    return claims, email, subject


def _unique_username(db: Session, email: str) -> str:
    local_part = email.split("@", 1)[0]
    base = re.sub(r"[^a-zA-Z0-9_.-]", "", local_part)[:40] or "coffee-customer"
    username = base
    suffix = 1
    while db.query(models.User.id).filter(models.User.username == username).first():
        marker = f"-{suffix}"
        username = f"{base[:50 - len(marker)]}{marker}"
        suffix += 1
    return username


def _login_from_claims(provider: str, claims: dict, email: str, subject: str, db: Session):
    subject_column = models.User.google_sub if provider == "google" else models.User.apple_sub
    user = db.query(models.User).filter(subject_column == subject).first()
    if user is None:
        if not email:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The provider did not return an email for this account")
        user = db.query(models.User).filter(models.User.email.ilike(email)).first()
        if user is not None:
            linked_subject = user.google_sub if provider == "google" else user.apple_sub
            if linked_subject and linked_subject != subject:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This email is linked to a different provider account")
            if provider == "google":
                user.google_sub = subject
            else:
                user.apple_sub = subject
            db.commit()
            db.refresh(user)
    if user is None:
        provider_name = claims.get("name")
        user = models.User(
            username=_unique_username(db, email),
            email=email,
            hashed_password=get_password_hash(secrets.token_urlsafe(40)),
            full_name=(provider_name or email.split("@", 1)[0])[:100],
            role="CUSTOMER",
            google_sub=subject if provider == "google" else None,
            apple_sub=subject if provider == "apple" else None,
            profile_picture_url=(claims.get("picture") or "")[:500] or None,
        )
        db.add(user)
        try:
            db.commit()
        except Exception:
            db.rollback()
            user = db.query(models.User).filter(models.User.email.ilike(email)).first()
            if user is None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Could not create the account")
        else:
            db.refresh(user)
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive")
    if not user.email_verified:
        user.email_verified = True
        _clear_otp(user, "verify")
        db.commit()
        db.refresh(user)
    updates = False
    profile_picture_url = claims.get("picture")
    if profile_picture_url and user.profile_picture_url != profile_picture_url:
        user.profile_picture_url = profile_picture_url[:500]
        updates = True
    provider_name = claims.get("name")
    if provider_name and not user.full_name:
        user.full_name = provider_name[:100]
        updates = True
    if updates:
        db.commit()
        db.refresh(user)
    db.add(models.AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action=f"auth.{provider}_login",
        target_type="user",
        target_id=str(user.id),
        details=json.dumps({"provider": provider, "role": user.role}),
    ))
    db.commit()
    return _issue_login_token(user, db)


def _exchange_google_code(code: str):
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI")
    if not client_id or not client_secret or not redirect_uri:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google sign-in is not configured yet")

    payload = urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode("utf-8")
    exchange_request = UrlRequest(
        "https://oauth2.googleapis.com/token",
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(exchange_request, timeout=15) as response:
            token_response = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google authorization code was rejected") from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google token exchange is temporarily unavailable") from error

    if not token_response.get("id_token") or not token_response.get("access_token"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google did not return the required identity tokens")
    return token_response


def _google_userinfo(access_token: str):
    request = UrlRequest(
        "https://openidconnect.googleapis.com/v1/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google profile information is temporarily unavailable") from error


def _social_login(provider: str, request: schemas.SocialLoginRequest, db: Session):
    claims, email, subject = _verified_social_claims(provider, request.id_token)
    return _login_from_claims(provider, claims, email, subject, db)

@router.post("/register", response_model=schemas.AuthMessage, status_code=status.HTTP_202_ACCEPTED)
def register_user(user_in: schemas.UserCreate, db: Session = Depends(get_db)):
    validate_strong_password(user_in.password)
    normalized_email = str(user_in.email).strip().lower()
    db_user = db.query(models.User).filter(
        (models.User.username == user_in.username) | (models.User.email == normalized_email)
    ).first()
    if db_user:
        if db_user.email.lower() == normalized_email and not db_user.email_verified:
            _issue_email_otp(db_user, "verify", db)
            return {"message": "A verification code was sent to your email address."}
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already registered"
        )
    
    hashed_pw = get_password_hash(user_in.password)
    new_user = models.User(
        username=user_in.username,
        email=normalized_email,
        hashed_password=hashed_pw,
        full_name=user_in.full_name,
        # Public registration must never grant elevated privileges.
        role="CUSTOMER",
        phone=user_in.phone,
        email_verified=False,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    db.add(models.AuditLog(
        actor_user_id=new_user.id,
        actor_role="CUSTOMER",
        action="auth.customer_registered",
        target_type="user",
        target_id=str(new_user.id),
    ))
    db.commit()
    _issue_email_otp(new_user, "verify", db)
    return {"message": "A verification code was sent to your email address."}


@router.post("/verify-email", response_model=schemas.AuthMessage)
def verify_email(request: schemas.EmailOtpVerify, db: Session = Depends(get_db)):
    email = str(request.email).strip().lower()
    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None or user.email_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The code is invalid or expired. Request a new code and try again.")
    if not _verify_email_otp(user, "verify", request.code, db):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The code is invalid or expired. Request a new code and try again.")
    user.email_verified = True
    _clear_otp(user, "verify")
    db.add(models.AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action="auth.email_verified",
        target_type="user",
        target_id=str(user.id),
    ))
    db.commit()
    return {"message": "Email verified. You can now sign in."}


@router.post("/resend-verification", response_model=schemas.AuthMessage)
def resend_verification(request: schemas.EmailOtpRequest, db: Session = Depends(get_db)):
    email = str(request.email).strip().lower()
    user = db.query(models.User).filter(models.User.email == email).first()
    if user and not user.email_verified:
        _issue_email_otp(user, "verify", db)
    return {"message": "If the account needs verification, a new code has been sent."}


@router.post("/password-reset/request", response_model=schemas.AuthMessage)
def request_password_reset(request: schemas.EmailOtpRequest, db: Session = Depends(get_db)):
    email = str(request.email).strip().lower()
    user = db.query(models.User).filter(models.User.email == email, models.User.email_verified.is_(True)).first()
    if user:
        try:
            _issue_email_otp(user, "reset", db)
        except HTTPException as error:
            if error.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                raise
    return {"message": "If a verified account exists for that email, a password reset code has been sent."}


@router.post("/password-reset/confirm", response_model=schemas.AuthMessage)
def confirm_password_reset(request: schemas.PasswordResetConfirm, db: Session = Depends(get_db)):
    email = str(request.email).strip().lower()
    user = db.query(models.User).filter(models.User.email == email, models.User.email_verified.is_(True)).first()
    if user is None or not _verify_email_otp(user, "reset", request.code, db):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The code is invalid or expired. Request a new code and try again.")
    validate_strong_password(request.new_password)
    user.hashed_password = get_password_hash(request.new_password)
    revoke_user_sessions(db, user.id)
    _clear_otp(user, "reset")
    db.add(models.AuditLog(actor_user_id=user.id, actor_role=user.role, action="auth.password_reset", target_type="user", target_id=str(user.id)))
    db.commit()
    return {"message": "Password updated. You can now sign in."}

def _authenticate_user(
    form_data: OAuth2PasswordRequestForm,
    db: Session,
    request: Request | None = None,
    *,
    allowed_roles=None,
    role_error_detail: str = "You do not have access to this portal",
):
    identifier = (form_data.username or "").strip()
    throttle_key = _login_throttle_key(identifier, request)
    _check_login_throttle(db, throttle_key)
    user = db.query(models.User).filter(
        or_(models.User.username == identifier, models.User.email.ilike(identifier))
    ).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        if user is None:
            verify_password(form_data.password, _DUMMY_LOGIN_HASH)
        _record_login_failure(db, throttle_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    _clear_login_failures(db, throttle_key)
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive")
    if not user.email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verify your email before signing in")
    if allowed_roles is not None and user.role not in allowed_roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=role_error_detail)
    return user


@router.post("/login", response_model=schemas.Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db), request: Request = None):
    user = _authenticate_user(form_data, db, request)
    db.add(models.AuditLog(actor_user_id=user.id, actor_role=user.role, action="auth.login", target_type="user", target_id=str(user.id), details=json.dumps({"role": user.role})))
    db.commit()
    return _issue_login_token(user, db, request)


@router.post("/admin/login", response_model=schemas.Token)
def admin_login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db), request: Request = None):
    user = _authenticate_user(
        form_data,
        db,
        request,
        allowed_roles={"ADMIN", "SUPER_ADMIN"},
        role_error_detail="Administrator account required",
    )
    db.add(models.AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action="auth.admin_login",
        target_type="user",
        target_id=str(user.id),
        details=json.dumps({"role": user.role}),
    ))
    db.commit()
    return _issue_login_token(user, db, request)


@router.post("/superadmin/login", response_model=schemas.Token)
def super_admin_login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db), request: Request = None):
    user = _authenticate_user(
        form_data,
        db,
        request,
        allowed_roles={"SUPER_ADMIN"},
        role_error_detail="Super Admin account required",
    )
    db.add(models.AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action="auth.super_admin_login",
        target_type="user",
        target_id=str(user.id),
        details=json.dumps({"role": user.role}),
    ))
    db.commit()
    return _issue_login_token(user, db, request)


@router.post("/staff/login", response_model=schemas.Token)
def staff_login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db), request: Request = None):
    user = _authenticate_user(
        form_data,
        db,
        request,
        allowed_roles={"STAFF"},
        role_error_detail="Staff account required",
    )
    db.add(models.AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action="auth.staff_login",
        target_type="user",
        target_id=str(user.id),
        details=json.dumps({"role": user.role, "must_change_password": user.must_change_password}),
    ))
    db.commit()
    return _issue_login_token(user, db, request)


@router.post("/refresh", response_model=schemas.Token)
def refresh_login_tokens(request: schemas.RefreshTokenRequest, db: Session = Depends(get_db)):
    payload = _decode_refresh_token(request.refresh_token)
    now = _utc_now()
    old_hash = _refresh_hash(request.refresh_token)
    session = db.query(models.AuthSession).filter(
        models.AuthSession.id == payload["sid"],
        models.AuthSession.refresh_token_hash == old_hash,
        models.AuthSession.revoked_at.is_(None),
        models.AuthSession.expires_at > now,
    ).with_for_update().first()
    user = db.query(models.User).filter(models.User.username == payload["sub"]).first()
    if not session or not user or session.user_id != user.id or not user.is_active or not user.email_verified:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")

    next_expiry = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    next_refresh = jose_jwt.encode(
        {"sub": user.username, "sid": session.id, "typ": "refresh", "jti": secrets.token_urlsafe(16), "exp": next_expiry, "iat": now},
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )
    rotated = db.query(models.AuthSession).filter(
        models.AuthSession.id == session.id,
        models.AuthSession.refresh_token_hash == old_hash,
        models.AuthSession.revoked_at.is_(None),
    ).update({
        models.AuthSession.refresh_token_hash: _refresh_hash(next_refresh),
        models.AuthSession.expires_at: next_expiry,
        models.AuthSession.last_used_at: now,
    }, synchronize_session=False)
    if rotated != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")
    db.commit()
    return _token_pair(user, session.id, next_refresh)


@router.post("/logout", response_model=schemas.AuthMessage)
def logout(request: schemas.RefreshTokenRequest, db: Session = Depends(get_db)):
    payload = _decode_refresh_token(request.refresh_token)
    token_hash = _refresh_hash(request.refresh_token)
    session = db.query(models.AuthSession).filter(
        models.AuthSession.id == payload["sid"],
        models.AuthSession.refresh_token_hash == token_hash,
        models.AuthSession.revoked_at.is_(None),
    ).first()
    if session:
        user = db.query(models.User).filter(models.User.id == session.user_id).first()
        session.revoked_at = _utc_now()
        if user:
            db.add(models.AuditLog(
                actor_user_id=user.id,
                actor_role=user.role,
                action="auth.logout",
                target_type="user",
                target_id=str(user.id),
                details=json.dumps({"session_id": session.id}),
            ))
        db.commit()
    return {"message": "Signed out successfully."}


@router.post("/google", response_model=schemas.Token)
def login_with_google(
    code_request: schemas.GoogleCodeExchangeRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    expected_origin = (os.getenv("GOOGLE_REDIRECT_URI") or "").rstrip("/")
    request_origin = (request.headers.get("origin") or "").rstrip("/")
    requested_with = request.headers.get("x-requested-with")
    if not expected_origin or not request_origin or not hmac.compare_digest(request_origin, expected_origin):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Google sign-in origin is not allowed")
    if requested_with != "XmlHttpRequest":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Google sign-in request could not be verified")

    token_response = _exchange_google_code(code_request.code)
    claims, email, subject = _verified_social_claims("google", token_response["id_token"])
    profile = _google_userinfo(token_response["access_token"])
    if profile.get("sub") != subject:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google profile did not match the verified identity")
    claims["name"] = claims.get("name") or profile.get("name")
    claims["picture"] = claims.get("picture") or profile.get("picture")
    return _login_from_claims("google", claims, email, subject, db)


@router.post("/apple", response_model=schemas.Token)
def login_with_apple(request: schemas.SocialLoginRequest, db: Session = Depends(get_db)):
    return _social_login("apple", request, db)

@router.get("/me", response_model=schemas.UserResponse)
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=schemas.UserResponse)
def update_my_profile(
    profile: schemas.ProfileUpdate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if profile.full_name is not None:
        current_user.full_name = profile.full_name.strip()
    if profile.phone is not None:
        current_user.phone = profile.phone.strip()
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/change-password", response_model=schemas.AuthMessage)
def change_password(
    request: schemas.PasswordChange,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
    http_request: Request = None,
):
    if request.new_password != request.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    if not verify_password(request.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    validate_strong_password(request.new_password)
    current_user.hashed_password = get_password_hash(request.new_password)
    current_user.must_change_password = False
    current_session_id = None
    if http_request:
        bearer = http_request.headers.get("authorization", "")
        if bearer.lower().startswith("bearer "):
            try:
                current_session_id = jose_jwt.decode(bearer[7:].strip(), JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM]).get("sid")
            except jose_jwt.PyJWTError:
                current_session_id = None
    revoke_user_sessions(db, current_user.id, except_session_id=current_session_id)
    db.add(models.AuditLog(
        actor_user_id=current_user.id,
        actor_role=current_user.role,
        action="auth.password_changed",
        target_type="user",
        target_id=str(current_user.id),
        details=json.dumps({"role": current_user.role, "must_change_password": False}),
    ))
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/accept-staff-invite", response_model=schemas.AuthMessage)
def accept_staff_invite(request: schemas.StaffInviteAccept, db: Session = Depends(get_db)):
    pepper = os.getenv("OTP_HASH_SECRET")
    if not pepper:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Staff invitations are not configured")
    digest = hmac.new(pepper.encode("utf-8"), request.token.encode("utf-8"), hashlib.sha256).hexdigest()
    user = db.query(models.User).filter(models.User.invite_token_hash == digest).first()
    if not user or user.role != "STAFF" or not user.invite_expires_at or user.invite_expires_at <= _utc_now():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This invitation is invalid or expired")
    validate_strong_password(request.password)
    user.hashed_password = get_password_hash(request.password)
    user.must_change_password = True
    user.email_verified = True
    user.is_active = True
    user.invite_token_hash = None
    user.invite_expires_at = None
    db.add(models.AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action="auth.staff_invite_accepted",
        target_type="user",
        target_id=str(user.id),
    ))
    db.commit()
    return {"message": "Staff access is ready. You can now sign in."}

