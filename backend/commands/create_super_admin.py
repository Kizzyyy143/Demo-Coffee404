"""One-time secure CLI command to bootstrap the initial SUPER_ADMIN account.

Usage (from the backend/ directory):
    python -m commands.create_super_admin

Reads credentials from environment variables when provided:
    BOOTSTRAP_SUPER_ADMIN_EMAIL
    BOOTSTRAP_SUPER_ADMIN_FULL_NAME
    BOOTSTRAP_SUPER_ADMIN_PASSWORD
    BOOTSTRAP_SUPER_ADMIN_USERNAME   (optional; derived from email when omitted)

Otherwise prompts securely on the terminal using getpass for the password.
Never logs, prints, or returns the password.
"""

from __future__ import annotations

import getpass
import json
import os
import re
import sys
from typing import Optional

from dotenv import load_dotenv
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

# Ensure backend/ imports resolve regardless of invocation path.
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

load_dotenv(os.path.join(BACKEND_DIR, ".env"), override=False)

from auth import get_password_hash, validate_strong_password  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from migrations import migrate_existing_schema  # noqa: E402
import models  # noqa: E402

BOOTSTRAP_KEY = "initial-super-admin"
_email_adapter = TypeAdapter(EmailStr)

ROLE_CATALOG = (
    ("CUSTOMER", "Customer account"),
    ("STAFF", "Coffee shop staff account"),
    ("ADMIN", "Coffee shop manager account"),
    ("SUPER_ADMIN", "Full system administration"),
)

PERMISSION_CATALOG = (
    ("manage_orders", "Manage orders", "View and update customer orders and collect payments."),
    ("manage_products", "Manage products", "Create, update, and remove products and categories."),
    ("manage_inventory", "Manage inventory", "View and update stock records."),
    ("manage_customers", "Manage customers", "View and maintain customer records."),
    ("view_reports", "View reports", "View sales analytics and reports."),
)


class BootstrapError(RuntimeError):
    """Raised when initial Super Admin bootstrap is refused or invalid."""


def ensure_rbac_catalog(db: Session) -> None:
    """Idempotently ensure core roles and staff permissions exist."""
    for role_name, description in ROLE_CATALOG:
        if not db.query(models.Role.id).filter(models.Role.name == role_name).first():
            db.add(models.Role(name=role_name, description=description))
    for key, label, description in PERMISSION_CATALOG:
        if not db.query(models.StaffPermission.id).filter(models.StaffPermission.key == key).first():
            db.add(models.StaffPermission(key=key, label=label, description=description))
    db.flush()


def _normalize_email(raw_email: str) -> str:
    candidate = (raw_email or "").strip().lower()
    try:
        return str(_email_adapter.validate_python(candidate)).strip().lower()
    except ValidationError as exc:
        raise BootstrapError("Provide a valid email address for the initial Super Admin.") from exc


def _normalize_full_name(raw_name: str) -> str:
    full_name = (raw_name or "").strip()
    if len(full_name) < 2 or len(full_name) > 100:
        raise BootstrapError("Full name must be between 2 and 100 characters.")
    return full_name


def _derive_unique_username(db: Session, email: str, preferred: Optional[str] = None) -> str:
    raw_base = (preferred or "").strip() or email.split("@", 1)[0]
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]", "", raw_base)[:40] or "superadmin"
    if len(cleaned) < 3:
        cleaned = f"{cleaned}-admin"
    candidate = cleaned
    suffix = 1
    while db.query(models.User.id).filter(models.User.username == candidate).first():
        marker = f"-{suffix}"
        candidate = f"{cleaned[:50 - len(marker)]}{marker}"
        suffix += 1
    return candidate


def bootstrap_super_admin(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    username: Optional[str] = None,
    source: str = "cli",
) -> models.User:
    """Create the single initial SUPER_ADMIN account and audit the bootstrap.

    Refuses duplicate initialization if either a SUPER_ADMIN user or a
    super_admin_bootstrap marker row already exists.
    Never logs or stores the plaintext password.
    """
    ensure_rbac_catalog(db)

    if db.query(models.SuperAdminBootstrap.key).filter(
        models.SuperAdminBootstrap.key == BOOTSTRAP_KEY
    ).first():
        raise BootstrapError("Initial Super Admin bootstrap has already been completed.")

    if db.query(models.User.id).filter(models.User.role == "SUPER_ADMIN").first():
        raise BootstrapError("A SUPER_ADMIN account already exists. Duplicate bootstrap is disabled.")

    normalized_email = _normalize_email(email)
    normalized_name = _normalize_full_name(full_name)

    try:
        validate_strong_password(password)
    except Exception as exc:
        detail = getattr(exc, "detail", "Password does not meet strength requirements.")
        raise BootstrapError(str(detail)) from None

    if db.query(models.User.id).filter(models.User.email.ilike(normalized_email)).first():
        raise BootstrapError(
            "An account with this email already exists. Use a unique email for the initial Super Admin."
        )

    final_username = _derive_unique_username(db, normalized_email, username)

    user = models.User(
        username=final_username,
        email=normalized_email,
        hashed_password=get_password_hash(password),
        full_name=normalized_name,
        role="SUPER_ADMIN",
        email_verified=True,
        is_active=True,
        must_change_password=False,
    )
    db.add(user)
    db.flush()

    db.add(models.SuperAdminBootstrap(key=BOOTSTRAP_KEY, user_id=user.id))
    db.add(models.AuditLog(
        actor_user_id=user.id,
        actor_role="SUPER_ADMIN",
        action="super_admin.bootstrapped",
        target_type="user",
        target_id=str(user.id),
        details=json.dumps(
            {
                "email": normalized_email,
                "username": final_username,
                "full_name": normalized_name,
                "role": "SUPER_ADMIN",
                "source": source,
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
    ))
    db.commit()
    db.refresh(user)
    return user


def _read_inputs() -> tuple[str, str, str, Optional[str], str]:
    env_email = os.getenv("BOOTSTRAP_SUPER_ADMIN_EMAIL", "").strip()
    env_full_name = os.getenv("BOOTSTRAP_SUPER_ADMIN_FULL_NAME", "").strip()
    env_password = os.getenv("BOOTSTRAP_SUPER_ADMIN_PASSWORD", "")
    env_username = os.getenv("BOOTSTRAP_SUPER_ADMIN_USERNAME", "").strip() or None

    has_any_env = bool(env_email or env_full_name or env_password or env_username)
    if has_any_env and not (env_email and env_full_name and env_password):
        raise BootstrapError(
            "Set BOOTSTRAP_SUPER_ADMIN_EMAIL, BOOTSTRAP_SUPER_ADMIN_FULL_NAME, and "
            "BOOTSTRAP_SUPER_ADMIN_PASSWORD together, or unset all three for interactive prompts."
        )

    if env_email and env_full_name and env_password:
        return env_email, env_full_name, env_password, env_username, "env"

    if not sys.stdin.isatty():
        raise BootstrapError(
            "No interactive terminal detected. Provide BOOTSTRAP_SUPER_ADMIN_EMAIL, "
            "BOOTSTRAP_SUPER_ADMIN_FULL_NAME, and BOOTSTRAP_SUPER_ADMIN_PASSWORD via environment variables."
        )

    print("Initial Super Admin bootstrap (one-time setup)")
    email = input("Initial Super Admin email: ").strip()
    full_name = input("Initial Super Admin full name: ").strip()
    username = input("Initial Super Admin username (optional, press Enter to derive from email): ").strip() or None
    password = getpass.getpass("Initial Super Admin password (min 12 chars, upper/lower/digit): ")
    confirm_password = getpass.getpass("Confirm password: ")
    if password != confirm_password:
        raise BootstrapError("Passwords do not match.")
    return email, full_name, password, username, "cli"


def main() -> int:
    migrate_existing_schema(engine)
    Base.metadata.create_all(bind=engine)
    migrate_existing_schema(engine)

    db = SessionLocal()
    try:
        # Fail fast before prompting if bootstrap is already complete.
        if db.query(models.SuperAdminBootstrap.key).filter(
            models.SuperAdminBootstrap.key == BOOTSTRAP_KEY
        ).first() or db.query(models.User.id).filter(models.User.role == "SUPER_ADMIN").first():
            print("Bootstrap refused: an initial SUPER_ADMIN account already exists.", file=sys.stderr)
            return 1

        email, full_name, password, username, source = _read_inputs()
        user = bootstrap_super_admin(
            db,
            email=email,
            full_name=full_name,
            password=password,
            username=username,
            source=source,
        )
        print(
            f"Initial SUPER_ADMIN created successfully (id={user.id}, username={user.username}, email={user.email})."
        )
        return 0
    except BootstrapError as exc:
        db.rollback()
        print(f"Bootstrap refused: {exc}", file=sys.stderr)
        return 1
    except Exception:
        db.rollback()
        print("Bootstrap failed due to an unexpected error.", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
