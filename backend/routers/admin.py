import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from auth import get_current_manager, get_current_super_admin, get_password_hash, revoke_user_sessions, validate_strong_password
from database import get_db
from email_service import send_staff_invite_email
import models
import schemas

router = APIRouter(prefix="/admin", tags=["Super Admin"])
PERMISSION_KEYS = {"manage_orders", "manage_products", "manage_inventory", "manage_customers", "view_reports"}


def _audit(db: Session, actor: models.User, action: str, target_type: str, target_id=None, details=None):
    db.add(models.AuditLog(
        actor_user_id=actor.id,
        actor_role=actor.role,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        details=json.dumps(details, ensure_ascii=False, sort_keys=True) if details is not None else None,
    ))


def _set_permissions(db: Session, user: models.User, permission_keys, granted_by: models.User):
    keys = set(permission_keys or [])
    unknown = keys - PERMISSION_KEYS
    if unknown:
        raise HTTPException(status_code=400, detail="One or more staff permissions are invalid")
    db.query(models.UserPermission).filter(models.UserPermission.user_id == user.id).delete()
    rows = db.query(models.StaffPermission).filter(models.StaffPermission.key.in_(keys)).all() if keys else []
    for permission in rows:
        db.add(models.UserPermission(user_id=user.id, permission_id=permission.id, granted_by_user_id=granted_by.id))


def _invite(user: models.User, db: Session):
    pepper = os.getenv("OTP_HASH_SECRET")
    if not pepper or len(pepper.encode("utf-8")) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Staff invitations are not configured")
    token = secrets.token_urlsafe(36)
    digest = hmac.new(pepper.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()
    user.invite_token_hash = digest
    user.invite_expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)
    user.is_active = False
    user.email_verified = False
    revoke_user_sessions(db, user.id)
    db.commit()
    base_url = os.getenv("FRONTEND_BASE_URL", "http://localhost:5173").rstrip("/")
    invite_url = f"{base_url}/staff/accept-invite?token={token}"
    try:
        send_staff_invite_email(user.email, user.full_name or user.username, invite_url)
    except Exception as error:
        user.invite_token_hash = None
        user.invite_expires_at = None
        db.commit()
        raise HTTPException(status_code=503, detail="The staff invitation email could not be sent") from error


@router.get("/roles")
def list_roles(db: Session = Depends(get_db), _admin: models.User = Depends(get_current_super_admin)):
    return db.query(models.Role).order_by(models.Role.id).all()


@router.get("/public-settings", response_model=schemas.PublicSiteSettingsResponse)
def get_public_site_settings(request: Request, db: Session = Depends(get_db)):
    settings = {row.key: row.value for row in db.query(models.SystemSetting).filter(
        models.SystemSetting.key.in_(("home_hero_image_url", "approach_image_url"))
    ).all()}
    base_url = str(request.base_url).rstrip("/")
    return {
        "hero_image_url": f"{base_url}{settings['home_hero_image_url']}" if settings.get("home_hero_image_url") else None,
        "approach_image_url": f"{base_url}{settings['approach_image_url']}" if settings.get("approach_image_url") else None,
    }


@router.get("/settings", response_model=schemas.SystemSettingsResponse)
def get_system_settings(request: Request, db: Session = Depends(get_db), _admin: models.User = Depends(get_current_super_admin)):
    saved_images = {row.key: row.value for row in db.query(models.SystemSetting).filter(
        models.SystemSetting.key.in_(("home_hero_image_url", "approach_image_url"))
    ).all()}
    return {
        "app_environment": os.getenv("APP_ENV", "development"),
        "google_oauth_enabled": bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")),
        "email_delivery_enabled": bool(os.getenv("MAIL_USERNAME") and os.getenv("MAIL_PASSWORD") and os.getenv("MAIL_FROM")),
        "role_names": [role.name for role in db.query(models.Role).order_by(models.Role.id).all()],
        "staff_permissions": [permission.key for permission in db.query(models.StaffPermission).order_by(models.StaffPermission.key).all()],
        "hero_image_url": f"{str(request.base_url).rstrip('/')}{saved_images['home_hero_image_url']}" if saved_images.get("home_hero_image_url") else None,
        "approach_image_url": f"{str(request.base_url).rstrip('/')}{saved_images['approach_image_url']}" if saved_images.get("approach_image_url") else None,
    }


def _update_site_image(
    setting_key: str,
    payload: schemas.SystemHeroImageUpdate,
    request: Request,
    db: Session,
    admin: models.User,
):
    image_path = urlparse(payload.image_url).path
    if not re.fullmatch(r"/uploads/[a-f0-9]{32}\.(?:jpg|png|webp|gif)", image_path, flags=re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Choose an image uploaded to CoffeeWeb first")

    setting = db.query(models.SystemSetting).filter(models.SystemSetting.key == setting_key).first()
    if setting is None:
        setting = models.SystemSetting(key=setting_key)
        db.add(setting)
    setting.value = image_path
    setting.updated_by_user_id = admin.id
    db.add(models.AuditLog(
        actor_user_id=admin.id,
        actor_role=admin.role,
        action="system.hero_image_updated",
        target_type="system_setting",
        target_id=setting_key,
        details=json.dumps({"image_path": image_path}, sort_keys=True),
    ))
    db.commit()
    return {"image_url": f"{str(request.base_url).rstrip('/')}{image_path}"}


@router.put("/settings/hero-image", response_model=schemas.PublicSiteSettingsResponse)
def update_home_hero_image(
    payload: schemas.SystemHeroImageUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_super_admin),
):
    saved = _update_site_image("home_hero_image_url", payload, request, db, admin)
    return {"hero_image_url": saved["image_url"]}


@router.put("/settings/approach-image", response_model=schemas.PublicSiteSettingsResponse)
def update_approach_image(
    payload: schemas.SystemHeroImageUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_super_admin),
):
    saved = _update_site_image("approach_image_url", payload, request, db, admin)
    return {"approach_image_url": saved["image_url"]}


@router.get("/permissions", response_model=list[schemas.PermissionResponse])
def list_permissions(db: Session = Depends(get_db), _admin: models.User = Depends(get_current_manager)):
    return db.query(models.StaffPermission).order_by(models.StaffPermission.key).all()


@router.get("/staff", response_model=list[schemas.StaffResponse])
def list_staff(db: Session = Depends(get_db), _admin: models.User = Depends(get_current_manager)):
    return db.query(models.User).filter(models.User.role == "STAFF").order_by(models.User.created_at.desc()).all()


@router.post("/staff", response_model=schemas.StaffResponse, status_code=status.HTTP_201_CREATED)
def create_staff(
    request: schemas.StaffCreate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_super_admin),
):
    if admin.role != "SUPER_ADMIN":
        raise HTTPException(status_code=403, detail="Only Super Admins can create staff accounts")
    email = str(request.email).strip().lower()
    if request.password != request.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    validate_strong_password(request.password)
    if db.query(models.User.id).filter(models.User.email.ilike(email)).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    local = email.split("@", 1)[0]
    username = "".join(char for char in local if char.isalnum() or char in "_.-")[:40] or "staff"
    candidate = username
    suffix = 1
    while db.query(models.User.id).filter(models.User.username == candidate).first():
        candidate = f"{username[:44]}-{suffix}"
        suffix += 1
    user = models.User(
        username=candidate,
        email=email,
        hashed_password=get_password_hash(request.password),
        full_name=request.full_name.strip(),
        phone=request.phone,
        role="STAFF",
        is_active=request.is_active,
        email_verified=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    _set_permissions(db, user, request.permissions, admin)
    _audit(db, admin, "staff.created", "user", user.id, {"email": email, "permissions": sorted(set(request.permissions)), "is_active": request.is_active, "must_change_password": True})
    db.commit()
    db.refresh(user)
    return user


@router.put("/staff/{user_id}", response_model=schemas.StaffResponse)
def update_staff(
    user_id: int,
    request: schemas.StaffUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_manager),
):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.role == "STAFF").first()
    if not user:
        raise HTTPException(status_code=404, detail="Staff account not found")
    if request.permissions is not None and admin.role != "SUPER_ADMIN":
        raise HTTPException(status_code=403, detail="Only Super Admins can change staff permissions")
    changes = {}
    email_changed = False
    if request.full_name is not None:
        user.full_name = request.full_name.strip()
        changes["full_name"] = user.full_name
    if request.email is not None:
        email = str(request.email).strip().lower()
        duplicate = db.query(models.User.id).filter(models.User.email.ilike(email), models.User.id != user.id).first()
        if duplicate:
            raise HTTPException(status_code=409, detail="An account with this email already exists")
        if email != user.email:
            user.email = email
            user.email_verified = False
            user.is_active = False
            email_changed = True
            changes["email"] = email
            changes["is_active"] = False
    if request.phone is not None:
        user.phone = request.phone.strip()
        changes["phone"] = user.phone
    if request.is_active is not None:
        user.is_active = request.is_active
        changes["is_active"] = request.is_active
        if not request.is_active:
            revoke_user_sessions(db, user.id)
    permission_delta = None
    if request.permissions is not None:
        before = set(user.permissions)
        _set_permissions(db, user, request.permissions, admin)
        after = set(request.permissions)
        changes["permissions"] = sorted(after)
        if before != after:
            permission_delta = {
                "granted": sorted(after - before),
                "revoked": sorted(before - after),
                "permissions": sorted(after),
            }
    _audit(db, admin, "staff.updated", "user", user.id, changes)
    if permission_delta is not None:
        _audit(db, admin, "staff.permissions_updated", "user", user.id, permission_delta)
    db.commit()
    db.refresh(user)
    if email_changed:
        _invite(user, db)
        db.refresh(user)
    return user


@router.post("/staff/{user_id}/reset-access", response_model=schemas.AuthMessage)
def reset_staff_access(
    user_id: int,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_manager),
):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.role == "STAFF").first()
    if not user:
        raise HTTPException(status_code=404, detail="Staff account not found")
    _audit(db, admin, "staff.access_reset", "user", user.id)
    db.commit()
    _invite(user, db)
    return {"message": "A new staff invitation was sent."}


@router.post("/staff/{user_id}/reset-password", response_model=schemas.AuthMessage)
def reset_staff_password(
    user_id: int,
    request: schemas.StaffPasswordReset,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_manager),
):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.role == "STAFF").first()
    if not user:
        raise HTTPException(status_code=404, detail="Staff account not found")
    if request.password != request.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    validate_strong_password(request.password)
    user.hashed_password = get_password_hash(request.password)
    user.must_change_password = True
    revoke_user_sessions(db, user.id)
    _audit(db, admin, "staff.password_reset", "user", user.id, {"must_change_password": True})
    db.commit()
    return {"message": "Staff password reset. They must change it after signing in."}


@router.get("/audit-logs", response_model=list[schemas.AuditLogResponse])
def list_audit_logs(limit: int = 100, db: Session = Depends(get_db), _admin: models.User = Depends(get_current_super_admin)):
    limit = max(1, min(limit, 500))
    entries = db.query(models.AuditLog).order_by(models.AuditLog.created_at.desc()).limit(limit).all()
    result = []
    for entry in entries:
        result.append({
            "id": entry.id,
            "actor_user_id": entry.actor_user_id,
            "actor_username": entry.actor.username if entry.actor_user_id and entry.actor else None,
            "actor_role": entry.actor_role,
            "action": entry.action,
            "target_type": entry.target_type,
            "target_id": entry.target_id,
            "order_id": entry.order_id,
            "transaction_id": entry.transaction_id,
            "amount": entry.amount,
            "reason": entry.reason,
            "details": entry.details,
            "created_at": entry.created_at,
        })
    return result


@router.get("/staff/{user_id}/activity", response_model=list[schemas.AuditLogResponse])
def staff_activity(user_id: int, db: Session = Depends(get_db), _admin: models.User = Depends(get_current_manager)):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.role == "STAFF").first()
    if not user:
        raise HTTPException(status_code=404, detail="Staff account not found")
    entries = db.query(models.AuditLog).filter(models.AuditLog.actor_user_id == user_id).order_by(models.AuditLog.created_at.desc()).limit(200).all()
    return [{
        "id": entry.id,
        "actor_user_id": entry.actor_user_id,
        "actor_username": user.username,
        "actor_role": entry.actor_role,
        "action": entry.action,
        "target_type": entry.target_type,
        "target_id": entry.target_id,
        "order_id": entry.order_id,
        "transaction_id": entry.transaction_id,
        "amount": entry.amount,
        "reason": entry.reason,
        "details": entry.details,
        "created_at": entry.created_at,
    } for entry in entries]


def _admin_username(db: Session, email: str) -> str:
    local = email.split("@", 1)[0]
    base = "".join(char for char in local if char.isalnum() or char in "_.-")[:40] or "manager"
    candidate = base
    suffix = 1
    while db.query(models.User.id).filter(models.User.username == candidate).first():
        candidate = f"{base[:44]}-{suffix}"
        suffix += 1
    return candidate


@router.get("/admins", response_model=list[schemas.StaffResponse])
def list_admin_accounts(db: Session = Depends(get_db), _admin: models.User = Depends(get_current_super_admin)):
    return db.query(models.User).filter(models.User.role == "ADMIN").order_by(models.User.created_at.desc()).all()


@router.post("/admins", response_model=schemas.StaffResponse, status_code=status.HTTP_201_CREATED)
def create_admin_account(
    request: schemas.AdminCreate,
    db: Session = Depends(get_db),
    actor: models.User = Depends(get_current_super_admin),
):
    email = str(request.email).strip().lower()
    if request.password != request.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    validate_strong_password(request.password)
    if db.query(models.User.id).filter(models.User.email.ilike(email)).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = models.User(
        username=_admin_username(db, email),
        email=email,
        hashed_password=get_password_hash(request.password),
        full_name=request.full_name.strip(),
        phone=request.phone,
        role="ADMIN",
        is_active=request.is_active,
        email_verified=True,
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    _audit(db, actor, "admin.created", "user", user.id, {"email": email, "is_active": request.is_active, "must_change_password": True})
    db.commit()
    db.refresh(user)
    return user


@router.put("/admins/{user_id}", response_model=schemas.StaffResponse)
def update_admin_account(
    user_id: int,
    request: schemas.AdminUpdate,
    db: Session = Depends(get_db),
    actor: models.User = Depends(get_current_super_admin),
):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.role == "ADMIN").first()
    if not user:
        raise HTTPException(status_code=404, detail="Admin account not found")
    changes = {}
    if request.full_name is not None:
        user.full_name = request.full_name.strip()
        changes["full_name"] = user.full_name
    if request.email is not None:
        email = str(request.email).strip().lower()
        duplicate = db.query(models.User.id).filter(models.User.email.ilike(email), models.User.id != user.id).first()
        if duplicate:
            raise HTTPException(status_code=409, detail="An account with this email already exists")
        if email != user.email:
            user.email = email
            user.email_verified = False
            user.is_active = False
            user.must_change_password = True
            changes.update({"email": email, "is_active": False, "must_change_password": True})
    if request.phone is not None:
        user.phone = request.phone.strip()
        changes["phone"] = user.phone
    if request.is_active is not None:
        user.is_active = request.is_active
        changes["is_active"] = request.is_active
        if not request.is_active:
            revoke_user_sessions(db, user.id)
    _audit(db, actor, "admin.updated", "user", user.id, changes)
    db.commit()
    db.refresh(user)
    return user


@router.post("/admins/{user_id}/reset-password", response_model=schemas.AuthMessage)
def reset_admin_password(
    user_id: int,
    request: schemas.StaffPasswordReset,
    db: Session = Depends(get_db),
    actor: models.User = Depends(get_current_super_admin),
):
    user = db.query(models.User).filter(models.User.id == user_id, models.User.role == "ADMIN").first()
    if not user:
        raise HTTPException(status_code=404, detail="Admin account not found")
    if request.password != request.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    validate_strong_password(request.password)
    user.hashed_password = get_password_hash(request.password)
    user.must_change_password = True
    revoke_user_sessions(db, user.id)
    _audit(db, actor, "admin.password_reset", "user", user.id, {"must_change_password": True})
    db.commit()
    return {"message": "Admin password reset. They must change it after signing in."}
