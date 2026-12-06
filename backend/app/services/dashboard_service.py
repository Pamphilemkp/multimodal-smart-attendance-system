from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, local_date, utcnow
from app.models import (
    AttendanceRecord,
    AttendanceSession,
    AuditLog,
    BiometricConsent,
    Classroom,
    DeviceNode,
    FaceTemplate,
    RFIDCard,
    Student,
    User,
)
from app.recognition.factory import get_recognition_adapter
from app.services.attendance_service import _failed_count, failure_page
from app.services.runtime import get_runtime


def summary(db: Session) -> dict:
    runtime = get_runtime(db)
    today = local_date(utcnow(), runtime.school_timezone)
    recognition = get_recognition_adapter().status()
    recent_audit = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(8)).all()
    failures, *_rest = failure_page(db, 1, 8)
    seen = 0
    devices = db.scalars(select(DeviceNode)).all()
    now = utcnow()
    for device in devices:
        moment = as_utc(device.last_seen_at)
        mode = (getattr(device, "device_mode", None) or "physical").strip().lower()
        if (
            device.is_active
            and mode == "physical"
            and moment is not None
            and (now - moment).total_seconds() <= runtime.device_online_seconds
        ):
            seen += 1
    face_profiles = db.scalar(
        select(func.count(func.distinct(FaceTemplate.student_id))).where(
            FaceTemplate.is_active.is_(True),
            FaceTemplate.student_id.in_(
                select(BiometricConsent.student_id).where(
                    BiometricConsent.is_active.is_(True),
                    BiometricConsent.purpose == "attendance_verification",
                )
            ),
        )
    ) or 0
    return {
        "timezone": runtime.school_timezone,
        "school_today": today,
        "student_count": _count(db, Student),
        "active_student_count": _count_active(db, Student),
        "classroom_count": _count(db, Classroom),
        "active_classroom_count": _count_active(db, Classroom),
        "device_count": _count(db, DeviceNode),
        "active_device_count": _count_active(db, DeviceNode),
        "devices_seen_recently": seen,
        "rfid_card_count": int(db.scalar(select(func.count()).select_from(RFIDCard).where(RFIDCard.is_active.is_(True))) or 0),
        "face_profile_count": int(face_profiles),
        "today_verified_attendance": int(
            db.scalar(
                select(func.count()).select_from(AttendanceRecord).where(
                    AttendanceRecord.attendance_date == today,
                    AttendanceRecord.verification_method == "rfid_face",
                )
            )
            or 0
        ),
        "today_manual_attendance": int(
            db.scalar(
                select(func.count()).select_from(AttendanceRecord).where(
                    AttendanceRecord.attendance_date == today,
                    AttendanceRecord.verification_method == "manual_override",
                )
            )
            or 0
        ),
        "today_failed_attempts": _failed_count(db, today, runtime.school_timezone),
        "today_late_count": int(
            db.scalar(
                select(func.count()).select_from(AttendanceRecord).where(
                    AttendanceRecord.attendance_date == today,
                    AttendanceRecord.is_late.is_(True),
                )
            )
            or 0
        ),
        "open_session_count": int(
            db.scalar(select(func.count()).select_from(AttendanceSession).where(AttendanceSession.status == "open")) or 0
        ),
        "recent_activity": [_audit(db, row) for row in recent_audit],
        "recent_failures": failures,
        "recognition_operational": recognition.operational,
        "recognition_message": recognition.message,
    }


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def _count_active(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model).where(model.is_active.is_(True))) or 0)


def _audit(db: Session, row: AuditLog) -> dict:
    actor = db.get(User, row.actor_user_id) if row.actor_user_id else None
    return {
        "id": row.id,
        "actor_user_id": row.actor_user_id,
        "actor_name": actor.full_name if actor else None,
        "action": row.action,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "details": row.details,
        "created_at": row.created_at,
    }


def list_audit(db: Session, page: int, page_size: int, action: str | None):
    from app.services.listing import paginate

    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if action:
        stmt = stmt.where(AuditLog.action == action)
    rows, total, page, page_size, pages = paginate(db, stmt, page, page_size)
    return [_audit(db, row) for row in rows], total, page, page_size, pages
