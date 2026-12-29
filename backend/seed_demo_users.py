"""Create local demo portal accounts without changing existing accounts.

Run from backend/ after setting APP_ENV=development,
ENABLE_DEMO_ACCOUNTS=true, and the three
DEMO_*_PASSWORD environment variables in backend/.env. The command refuses
to run outside development. Passwords are hashed with the app's bcrypt helper and
are never printed or stored in audit details.
"""

from __future__ import annotations

import json
import os
import sys

from dotenv import load_dotenv
from sqlalchemy.orm import Session

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

load_dotenv(os.path.join(BACKEND_DIR, ".env"), override=False)

from auth import get_password_hash  # noqa: E402
from commands.create_super_admin import ensure_rbac_catalog  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from demo_mode import demo_seed_is_enabled  # noqa: E402
from migrations import migrate_existing_schema  # noqa: E402
import models  # noqa: E402


DEMO_ACCOUNTS = (
    {"username": "staff", "email": "staff@coffeeweb.example", "full_name": "Demo Staff", "role": "STAFF", "password_env": "DEMO_STAFF_PASSWORD"},
    {"username": "admin", "email": "admin@coffeeweb.example", "full_name": "Demo Admin", "role": "ADMIN", "password_env": "DEMO_ADMIN_PASSWORD"},
    {"username": "superadmin", "email": "superadmin@coffeeweb.example", "full_name": "Demo Super Admin", "role": "SUPER_ADMIN", "password_env": "DEMO_SUPERADMIN_PASSWORD"},
)


class DemoSeedError(RuntimeError):
    pass


def seed_demo_users(
    db: Session,
    passwords: dict[str, str],
    *,
    app_env: str | None = None,
    enabled: str | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """Create missing demo accounts and skip exact existing matches.

    A username/email collision with a different account or role aborts the
    transaction. Existing user passwords, roles, and status are never changed.
    """
    effective_env = app_env if app_env is not None else os.getenv("APP_ENV", "development")
    effective_enabled = enabled if enabled is not None else os.getenv("ENABLE_DEMO_ACCOUNTS", "false")
    if not demo_seed_is_enabled(effective_env, effective_enabled):
        raise DemoSeedError("Demo account seeding requires APP_ENV=development and ENABLE_DEMO_ACCOUNTS=true.")

    ensure_rbac_catalog(db)
    created: list[str] = []
    skipped: list[str] = []
    conflicts: list[str] = []

    for definition in DEMO_ACCOUNTS:
        username = definition["username"]
        expected_email = definition["email"]
        by_username = db.query(models.User).filter(models.User.username == username).first()
        by_email = db.query(models.User).filter(models.User.email.ilike(expected_email)).first()

        if by_username is not None:
            if by_username.role == definition["role"] and (by_email is None or by_email.id == by_username.id):
                if username == "staff" and by_username.is_demo_account:
                    _ensure_demo_staff_order_permission(db, by_username)
                skipped.append(username)
                continue
            conflicts.append(username)
            continue
        if by_email is not None:
            conflicts.append(username)
            continue

        password = passwords.get(definition["password_env"], "")
        if not password:
            raise DemoSeedError(f"Set {definition['password_env']} in backend/.env to create the missing demo account.")
        if len(password) < 8 or len(password.encode("utf-8")) > 72:
            raise DemoSeedError(f"{definition['password_env']} must contain 8–72 UTF-8 bytes.")

        user = models.User(
            username=username,
            email=expected_email,
            full_name=definition["full_name"],
            role=definition["role"],
            hashed_password=get_password_hash(password),
            email_verified=True,
            is_active=True,
            is_demo_account=True,
            must_change_password=False,
        )
        db.add(user)
        db.flush()
        permissions = []
        if definition["role"] == "STAFF":
            permissions = ["manage_orders", "view_reports"]
            permission_rows = db.query(models.StaffPermission).filter(models.StaffPermission.key.in_(permissions)).all()
            for permission in permission_rows:
                db.add(models.UserPermission(user_id=user.id, permission_id=permission.id))
        db.add(models.AuditLog(
            actor_user_id=None,
            actor_role="SYSTEM",
            action="demo_account.seeded",
            target_type="user",
            target_id=str(user.id),
            details=json.dumps({"username": username, "role": definition["role"], "permissions": permissions}, sort_keys=True),
        ))
        created.append(username)

    db.commit()
    return created, skipped, conflicts


def _ensure_demo_staff_order_permission(db: Session, user: models.User) -> None:
    permission_rows = db.query(models.StaffPermission).filter(
        models.StaffPermission.key.in_(("manage_orders", "view_reports"))
    ).all()
    newly_granted = []
    for permission in permission_rows:
        assigned = db.query(models.UserPermission.id).filter_by(user_id=user.id, permission_id=permission.id).first()
        if assigned:
            continue
        db.add(models.UserPermission(user_id=user.id, permission_id=permission.id))
        newly_granted.append(permission.key)
    if newly_granted:
        db.add(models.AuditLog(
            actor_user_id=None,
            actor_role="SYSTEM",
            action="demo_account.permission_seeded",
            target_type="user",
            target_id=str(user.id),
            details=json.dumps({"username": user.username, "granted": sorted(newly_granted)}, sort_keys=True),
        ))


def main() -> int:
    app_env = os.getenv("APP_ENV", "development")
    enabled = os.getenv("ENABLE_DEMO_ACCOUNTS", "false")
    if not demo_seed_is_enabled(app_env, enabled):
        print("Demo account seeding requires APP_ENV=development and ENABLE_DEMO_ACCOUNTS=true.", file=sys.stderr)
        return 1

    passwords = {account["password_env"]: os.getenv(account["password_env"], "") for account in DEMO_ACCOUNTS}
    db = None
    try:
        migrate_existing_schema(engine)
        Base.metadata.create_all(bind=engine)
        migrate_existing_schema(engine)
        db = SessionLocal()
        created, skipped, conflicts = seed_demo_users(db, passwords)
        print(f"Demo account seed complete. Created: {len(created)}; already present: {len(skipped)}; conflicts: {len(conflicts)}.")
        if conflicts:
            print("Accounts were left unchanged due to existing username or email conflicts: " + ", ".join(conflicts), file=sys.stderr)
            return 1
        return 0
    except DemoSeedError as exc:
        if db:
            db.rollback()
        print(f"Demo account seed refused: {exc}", file=sys.stderr)
        return 1
    except Exception:
        if db:
            db.rollback()
        print("Demo account seed failed due to an unexpected error.", file=sys.stderr)
        return 1
    finally:
        if db:
            db.close()


if __name__ == "__main__":
    raise SystemExit(main())
