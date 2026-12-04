from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_csrf
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models import User
from app.recognition.factory import get_recognition_adapter
from app.schemas.dto import SettingsOut, SettingsUpdate
from app.services.audit import write_audit
from app.services.runtime import get_runtime, update_runtime

router = APIRouter(dependencies=[Depends(require_csrf)])


def _recognition(db: Session) -> dict:
    status = get_recognition_adapter().status()
    runtime = get_runtime(db)
    return {
        "adapter_name": status.adapter_name,
        "model_name": status.model_name,
        "model_version": status.model_version,
        "metric": status.metric,
        "threshold": runtime.sface_cosine_threshold,
        "models_installed": status.models_installed,
        "models_loaded": status.models_loaded,
        "operational": status.operational,
        "message": status.message,
    }


def _settings_out(db: Session) -> dict:
    runtime = get_runtime(db)
    settings = get_settings()
    return {
        "school_timezone": runtime.school_timezone,
        "verification_session_seconds": runtime.verification_session_seconds,
        "camera_capture_delay_ms": runtime.camera_capture_delay_ms,
        "camera_timeout_seconds": runtime.camera_timeout_seconds,
        "sface_cosine_threshold": runtime.sface_cosine_threshold,
        "min_face_size_px": runtime.min_face_size_px,
        "min_blur_variance": runtime.min_blur_variance,
        "device_online_seconds": runtime.device_online_seconds,
        "max_image_bytes": runtime.max_image_bytes,
        "dev_rfid_simulation": settings.simulation_enabled,
        "environment": settings.environment,
        "late_grace_minutes": settings.late_grace_minutes,
        "recognition": _recognition(db),
    }


@router.get("/settings", response_model=SettingsOut)
def get_settings_route(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _settings_out(db)


@router.put("/settings", response_model=SettingsOut)
def put_settings(body: SettingsUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_unset=True)
    if "school_timezone" in changes and changes["school_timezone"]:
        try:
            from app.core.timeutil import require_zone

            require_zone(changes["school_timezone"])
        except ValueError as exc:
            raise AppError(str(exc), 422) from exc
    update_runtime(db, changes)
    write_audit(db, user.id, "settings.updated", "settings", "runtime", {"fields": ",".join(sorted(changes))})
    db.commit()
    return _settings_out(db)


@router.get("/settings/recognition")
def recognition(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _recognition(db)


@router.post("/settings/recognition/reload")
def reload_models(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    status = get_recognition_adapter().reload()
    write_audit(db, user.id, "recognition.reloaded", "settings", "recognition", {"operational": status.operational})
    db.commit()
    return _recognition(db)
