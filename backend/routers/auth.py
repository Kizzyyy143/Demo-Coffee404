import os
import re
import secrets
import jwt as jose_jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import timedelta

from database import get_db
import models
import schemas
from auth import (
    verify_password,
    get_password_hash,
    create_access_token,
    get_current_user,
    ACCESS_TOKEN_EXPIRE_MINUTES
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_login_token(user: models.User):
    access_token = create_access_token(
        data={"sub": user.username, "role": user.role},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
    }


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
    if not subject or (email and not email_verified):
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


def _social_login(provider: str, request: schemas.SocialLoginRequest, db: Session):
    claims, email, subject = _verified_social_claims(provider, request.id_token)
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
        provider_name = claims.get("name") or request.full_name
        user = models.User(
            username=_unique_username(db, email),
            email=email,
            hashed_password=get_password_hash(secrets.token_urlsafe(40)),
            full_name=(provider_name or email.split("@", 1)[0])[:100],
            role="customer",
            google_sub=subject if provider == "google" else None,
            apple_sub=subject if provider == "apple" else None,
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
    return _issue_login_token(user)

@router.post("/register", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(user_in: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(
        (models.User.username == user_in.username) | (models.User.email == user_in.email)
    ).first()
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already registered"
        )
    
    hashed_pw = get_password_hash(user_in.password)
    new_user = models.User(
        username=user_in.username,
        email=user_in.email,
        hashed_password=hashed_pw,
        full_name=user_in.full_name,
        # Public registration must never grant elevated privileges.
        role="customer",
        phone=user_in.phone
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@router.post("/login", response_model=schemas.Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return _issue_login_token(user)


@router.post("/google", response_model=schemas.Token)
def login_with_google(request: schemas.SocialLoginRequest, db: Session = Depends(get_db)):
    return _social_login("google", request, db)


@router.post("/apple", response_model=schemas.Token)
def login_with_apple(request: schemas.SocialLoginRequest, db: Session = Depends(get_db)):
    return _social_login("apple", request, db)

@router.get("/me", response_model=schemas.UserResponse)
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user

