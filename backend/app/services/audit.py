from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.timeutil import utcnow
from app.models import AuditLog

_BLOCKED = ("password", "embedding", "api_key", "image", "token", "secret")


def safe_details(details: dict | None) -> dict | None:
    if not details:
        return None
    cleaned: dict = {}
    for key, value in details.items():
        if any(word in str(key).lower() for word in _BLOCKED):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            cleaned[str(key)[:80]] = value
    return cleaned or None


def write_audit(db: Session, actor_user_id: int | None, action: str, entity_type: str, entity_id: int | str, details: dict | None = None) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            details=safe_details(details),
            created_at=utcnow(),
        )
    )
