"""Development demo-account policy helpers shared by the CLI and API app."""

from __future__ import annotations

import json
from sqlalchemy.orm import Session

import models


def demo_seed_is_enabled(app_env: str, enabled: str | None) -> bool:
    return (app_env or "").strip().lower() == "development" and (enabled or "").strip().lower() in {
        "1", "true", "yes", "on",
    }


def disable_demo_accounts_in_production(db: Session) -> int:
    """Deactivate marked demo accounts and audit each change, idempotently."""
    accounts = db.query(models.User).filter(
        models.User.is_demo_account.is_(True),
        models.User.is_active.is_(True),
    ).all()
    for user in accounts:
        user.is_active = False
        db.add(models.AuditLog(
            actor_user_id=None,
            actor_role="SYSTEM",
            action="demo_account.disabled_in_production",
            target_type="user",
            target_id=str(user.id),
            reason="Demo accounts are not permitted in production.",
            details=json.dumps({"username": user.username, "role": user.role}, sort_keys=True),
        ))
    if accounts:
        db.commit()
    return len(accounts)
