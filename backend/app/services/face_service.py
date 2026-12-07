"""Enrollment stores an encrypted embedding and a revocable consent row. The only picture kept is a small encrypted preview for the student page (see profile_photo.py)."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ImageRejected
from app.core.result_codes import CONSENT_PURPOSE
from app.core.security import encrypt_embedding
from app.core.timeutil import utcnow
from app.devices.cameras import decode_image
from app.models import BiometricConsent, FaceTemplate, Student
from app.recognition.factory import get_recognition_adapter
from app.services.audit import write_audit
from app.services import profile_photo
from app.services.runtime import get_runtime


def has_enrolled_face(db: Session, student_id: int) -> bool:
    """True only when an active template and attendance-verification consent both exist."""
    template = db.scalar(
        select(FaceTemplate.id).where(FaceTemplate.student_id == student_id, FaceTemplate.is_active.is_(True)).limit(1)
    )
    consent = db.scalar(
        select(BiometricConsent.id).where(
            BiometricConsent.student_id == student_id,
            BiometricConsent.is_active.is_(True),
            BiometricConsent.purpose == CONSENT_PURPOSE,
        ).limit(1)
    )
    return template is not None and consent is not None


def face_status(db: Session, student_id: int) -> dict:
    student = db.get(Student, student_id)
    if student is None:
        raise AppError("Student not found", 404)
    templates = db.scalars(
        select(FaceTemplate).where(FaceTemplate.student_id == student_id, FaceTemplate.is_active.is_(True)).order_by(FaceTemplate.created_at.desc())
    ).all()
    consent = db.scalar(
        select(BiometricConsent).where(
            BiometricConsent.student_id == student_id,
            BiometricConsent.is_active.is_(True),
            BiometricConsent.purpose == CONSENT_PURPOSE,
        )
    )
    latest = templates[0] if templates else None
    return {
        "student_id": student_id,
        "enrolled": bool(templates) and consent is not None,
        "active_template_count": len(templates),
        "consent_active": consent is not None,
        "consent_purpose": CONSENT_PURPOSE if consent is not None else None,
        "model_name": latest.model_name if latest else None,
        "model_version": latest.model_version if latest else None,
        "has_photo": profile_photo.has_photo(student_id),
    }


def enroll_face(db: Session, student_id: int, image_bytes: bytes, filename: str | None, content_type: str | None, consent_acknowledged: bool, actor_id: int) -> dict:
    student = db.get(Student, student_id)
    if student is None or not student.is_active:
        raise AppError("Student not found", 404)
    if not consent_acknowledged:
        raise AppError("Biometric enrollment requires recorded consent for attendance verification", 400)
    runtime = get_runtime(db)
    try:
        image = decode_image(image_bytes, runtime.max_image_bytes, filename, content_type)
    except ImageRejected as exc:
        raise AppError(exc.detail, exc.status_code) from exc
    adapter = get_recognition_adapter()
    status = adapter.status()
    if not status.operational:
        raise AppError(status.message, 503)
    outcome = adapter.enroll(image, runtime.min_face_size_px, runtime.min_blur_variance)
    if outcome.status != "ok" or not outcome.embedding:
        message = outcome.message or "Face was not accepted"
        code = 503 if outcome.status == "error" else 400
        raise AppError(message, code)
    template = FaceTemplate(
        student_id=student_id,
        encrypted_embedding=encrypt_embedding(outcome.embedding),
        model_name=adapter.model_name,
        model_version=adapter.model_version,
        is_active=True,
        created_at=utcnow(),
    )
    db.add(template)
    consent = db.scalar(
        select(BiometricConsent).where(
            BiometricConsent.student_id == student_id,
            BiometricConsent.is_active.is_(True),
            BiometricConsent.purpose == CONSENT_PURPOSE,
        )
    )
    if consent is None:
        db.add(
            BiometricConsent(
                student_id=student_id,
                purpose=CONSENT_PURPOSE,
                granted_by_user_id=actor_id,
                granted_at=utcnow(),
                is_active=True,
                notes="Attendance verification only",
            )
        )
        write_audit(db, actor_id, "consent.granted", "student", student_id, {"purpose": CONSENT_PURPOSE})
    db.flush()
    write_audit(db, actor_id, "face.enrolled", "face_template", template.id, {"student_id": student_id, "model_name": adapter.model_name})
    db.commit()
    db.refresh(template)
    profile_photo.save_photo(student_id, image)
    count = len(db.scalars(select(FaceTemplate).where(FaceTemplate.student_id == student_id, FaceTemplate.is_active.is_(True))).all())
    return {
        "student_id": student_id,
        "template_id": template.id,
        "enrolled": True,
        "active_template_count": count,
        "model_name": template.model_name,
        "model_version": template.model_version,
    }


def delete_enrollment(db: Session, student_id: int, actor_id: int) -> dict:
    student = db.get(Student, student_id)
    if student is None:
        raise AppError("Student not found", 404)
    db.execute(delete(FaceTemplate).where(FaceTemplate.student_id == student_id))
    profile_photo.delete_photo(student_id)
    consents = db.scalars(select(BiometricConsent).where(BiometricConsent.student_id == student_id, BiometricConsent.is_active.is_(True))).all()
    now = utcnow()
    for consent in consents:
        consent.is_active = False
        consent.revoked_at = now
    write_audit(db, actor_id, "face.deleted", "student", student_id, {"templates_deleted": True})
    write_audit(db, actor_id, "consent.revoked", "student", student_id, {"purpose": CONSENT_PURPOSE})
    db.commit()
    return face_status(db, student_id)
