import os
import secrets
import warnings
from datetime import datetime, timezone, timedelta
from typing import Optional
import jwt
import bcrypt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from database import get_db
import models

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BACKEND_DIR, ".env"), override=False)

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY")
if not JWT_SECRET_KEY:
    if APP_ENV == "production":
        raise RuntimeError("JWT_SECRET_KEY must be configured before running CoffeeWeb in production")
    JWT_SECRET_KEY = secrets.token_urlsafe(64)
    warnings.warn("JWT_SECRET_KEY is unset; using an ephemeral development key. Configure backend/.env for persistent sessions.", RuntimeWarning)
if len(JWT_SECRET_KEY.encode("utf-8")) < 32:
    raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes")

JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256").strip().upper()
if JWT_ALGORITHM not in {"HS256", "HS384", "HS512"}:
    raise RuntimeError("JWT_ALGORITHM must be HS256, HS384, or HS512")

try:
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
except ValueError as error:
    raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be a positive integer") from error
if ACCESS_TOKEN_EXPIRE_MINUTES < 1 or ACCESS_TOKEN_EXPIRE_MINUTES > 60 * 24 * 30:
    raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 1 and 43200")
try:
    REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "14"))
except ValueError as error:
    raise RuntimeError("REFRESH_TOKEN_EXPIRE_DAYS must be a positive integer") from error
if REFRESH_TOKEN_EXPIRE_DAYS < 1 or REFRESH_TOKEN_EXPIRE_DAYS > 90:
    raise RuntimeError("REFRESH_TOKEN_EXPIRE_DAYS must be between 1 and 90")

# Compatibility aliases for existing imports; values still come from secure configuration.
SECRET_KEY = JWT_SECRET_KEY
ALGORITHM = JWT_ALGORITHM

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
optional_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False

def get_password_hash(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def validate_strong_password(password: str) -> None:
    if len(password) < 12 or len(password.encode("utf-8")) > 72:
        raise HTTPException(status_code=400, detail="Password must be 12–72 characters")
    if not any(char.islower() for char in password) or not any(char.isupper() for char in password) or not any(char.isdigit() for char in password):
        raise HTTPException(status_code=400, detail="Password must include uppercase, lowercase, and numeric characters")

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    to_encode.setdefault("jti", secrets.token_urlsafe(16))
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded_jwt


def revoke_user_sessions(db: Session, user_id: int, except_session_id: Optional[str] = None) -> int:
    query = db.query(models.AuthSession).filter(
        models.AuthSession.user_id == user_id,
        models.AuthSession.revoked_at.is_(None),
    )
    if except_session_id:
        query = query.filter(models.AuthSession.id != except_session_id)
    return query.update({models.AuthSession.revoked_at: datetime.now(timezone.utc).replace(tzinfo=None)}, synchronize_session=False)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db), request: Request = None) -> models.User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub", "sid", "typ"]})
        username: str = payload.get("sub")
        session_id = payload.get("sid")
        if username is None or payload.get("typ") != "access" or not isinstance(session_id, str):
            raise credentials_exception
    except (jwt.PyJWTError, Exception):
        raise credentials_exception
        
    user = db.query(models.User).filter(models.User.username == username).first()
    if user is None:
        raise credentials_exception
    auth_session = db.query(models.AuthSession).filter(
        models.AuthSession.id == session_id,
        models.AuthSession.user_id == user.id,
        models.AuthSession.revoked_at.is_(None),
        models.AuthSession.expires_at > datetime.now(timezone.utc).replace(tzinfo=None),
    ).first()
    if auth_session is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive")
    allowed_password_change = (
        request is not None
        and (
            (request.url.path == "/api/auth/me" and request.method == "GET")
            or (request.url.path == "/api/auth/change-password" and request.method == "POST")
        )
    )
    if user.must_change_password and not allowed_password_change:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Change your temporary password before continuing")
    return user

def get_optional_user(token: Optional[str] = Depends(optional_oauth2_scheme), db: Session = Depends(get_db), request: Request = None):
    if not token:
        return None
    return get_current_user(token=token, db=db, request=request)


def get_user_permission_keys(db: Session, user_id: int):
    return {
        row[0]
        for row in db.query(models.StaffPermission.key)
        .join(models.UserPermission, models.UserPermission.permission_id == models.StaffPermission.id)
        .filter(models.UserPermission.user_id == user_id)
        .all()
    }


def get_current_super_admin(current_user: models.User = Depends(get_current_user)) -> models.User:
    if current_user.role != "SUPER_ADMIN" or current_user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin access required"
        )
    return current_user


def get_current_manager(current_user: models.User = Depends(get_current_user)) -> models.User:
    """Administrators manage day-to-day operations; Super Admins inherit access."""
    if current_user.role not in {"ADMIN", "SUPER_ADMIN"} or current_user.must_change_password:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required")
    return current_user


def require_permission(permission_key: str):
    def check_permission(
        current_user: models.User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ):
        if current_user.role in {"ADMIN", "SUPER_ADMIN"}:
            return current_user
        if current_user.must_change_password or (current_user.role != "STAFF" and current_user.role not in {"ADMIN", "SUPER_ADMIN"}) or (current_user.role == "STAFF" and permission_key not in get_user_permission_keys(db, current_user.id)):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to access this resource")
        return current_user
    return check_permission


def get_current_admin(current_user: models.User = Depends(get_current_super_admin)) -> models.User:
    """Backward-compatible dependency name; only Super Admins pass."""
    return current_user
