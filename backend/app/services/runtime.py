"""Effective settings: environment defaults overridden by app_settings rows."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.timeutil import require_zone, utcnow
from app.models import AppSetting

INT_KEYS = {
    "verification_session_seconds": (5, 300),
    "camera_capture_delay_ms": (0, 10000),
    "min_face_size_px": (20, 2000),
    "device_online_seconds": (10, 86400),
    "max_image_bytes": (10_000, 10_000_000),
}
FLOAT_KEYS = {
    "camera_timeout_seconds": (0.5, 30.0),
    "sface_cosine_threshold": (0.0, 1.0),
    "min_blur_variance": (0.0, 10000.0),
}


@dataclass
class RuntimeConfig:
    school_timezone: str
    late_grace_minutes: int
    verification_session_seconds: int
    camera_capture_delay_ms: int
    camera_timeout_seconds: float
    sface_cosine_threshold: float
    min_face_size_px: int
    min_blur_variance: float
    device_online_seconds: int
    max_image_bytes: int


def _defaults(settings: Settings) -> RuntimeConfig:
    return RuntimeConfig(
        school_timezone=settings.school_timezone,
        late_grace_minutes=settings.late_grace_minutes,
        verification_session_seconds=settings.verification_session_seconds,
        camera_capture_delay_ms=settings.camera_capture_delay_ms,
        camera_timeout_seconds=settings.camera_timeout_seconds,
        sface_cosine_threshold=settings.sface_cosine_threshold,
        min_face_size_px=settings.min_face_size_px,
        min_blur_variance=settings.min_blur_variance,
        device_online_seconds=settings.device_online_seconds,
        max_image_bytes=settings.max_image_bytes,
    )


def get_runtime(db: Session) -> RuntimeConfig:
    settings = get_settings()
    current = _defaults(settings)
    # Board status reports (device_status:*) share this table but are not settings: do not load them on every request.
    rows = db.scalars(select(AppSetting).where(~AppSetting.key.like("device_status:%"))).all()
    stored = {row.key: row.value for row in rows}
    if "school_timezone" in stored:
        try:
            require_zone(stored["school_timezone"])
            current.school_timezone = stored["school_timezone"]
        except ValueError:
            pass
    for key, (low, high) in INT_KEYS.items():
        if key not in stored:
            continue
        try:
            value = int(stored[key])
        except ValueError:
            continue
        if low <= value <= high:
            setattr(current, key, value)
    for key, (low, high) in FLOAT_KEYS.items():
        if key not in stored:
            continue
        try:
            value = float(stored[key])
        except ValueError:
            continue
        if low <= value <= high:
            setattr(current, key, value)
    return current


def update_runtime(db: Session, changes: dict) -> RuntimeConfig:
    for key, value in changes.items():
        if value is None:
            continue
        if key == "school_timezone":
            require_zone(str(value))
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=str(value), updated_at=utcnow()))
        else:
            row.value = str(value)
            row.updated_at = utcnow()
    db.commit()
    return get_runtime(db)
