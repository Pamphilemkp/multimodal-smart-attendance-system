"""RFID identifies the student. Face comparison uses only that student's templates."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, ImageRejected
from app.core.result_codes import (
    ALREADY_MARKED,
    CAMERA_ERROR,
    DEVICE_ERROR,
    FACE_MISMATCH,
    FACE_VERIFIED,
    MULTIPLE_FACES_DETECTED,
    NO_FACE_DETECTED,
    SESSION_EXPIRED,
    STUDENT_NOT_FOUND,
    VERIFICATION_PENDING,
    display_for,
)
from app.core.security import decrypt_embedding
from app.core.timeutil import as_utc, local_date, period_key, utcnow
from app.core.uid import normalize_card_uid
from app.devices.cameras import CameraError, capture_frame, decode_image
from app.models import AttendanceRecord, DeviceEvent, DeviceNode, FaceTemplate, RFIDCard, Student, VerificationSession
from app.recognition.base import TemplateView
from app.recognition.factory import get_recognition_adapter
from app.schemas.dto import DeviceStatusOut
from app.services.audit import write_audit
from app.services.runtime import get_runtime

_CAMERA_MESSAGES = {"Camera not configured", "Camera error", "Image too large", "Invalid image"}


def process_scan(db: Session, device_node_id: int, event_id: str, card_uid: str) -> DeviceStatusOut:
    device = db.get(DeviceNode, device_node_id)
    if device is None or not device.is_active:
        raise AppError("Device authentication failed", 401)
    device.last_seen_at = utcnow()
    existing = db.scalar(
        select(DeviceEvent).where(DeviceEvent.device_node_id == device.id, DeviceEvent.event_id == event_id)
    )
    if existing is not None:
        db.commit()
        if existing.response_json:
            return DeviceStatusOut.model_validate_json(existing.response_json)
        return _status(DEVICE_ERROR, "Event incomplete")

    try:
        uid = normalize_card_uid(card_uid)
    except ValueError as exc:
        db.rollback()
        raise AppError(str(exc), 422) from exc

    event = DeviceEvent(
        device_node_id=device.id,
        event_id=event_id,
        event_type="rfid_scan",
        processing_status="processing",
        created_at=utcnow(),
    )
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(DeviceEvent).where(DeviceEvent.device_node_id == device_node_id, DeviceEvent.event_id == event_id)
        )
        if existing is not None and existing.response_json:
            return DeviceStatusOut.model_validate_json(existing.response_json)
        raise AppError("Duplicate event is already processing", 409)

    card = db.scalar(select(RFIDCard).where(RFIDCard.card_uid == uid))
    student = db.get(Student, card.student_id) if card is not None else None
    if card is None or not card.is_active or student is None or not student.is_active:
        return _store(db, event, _status(STUDENT_NOT_FOUND, "Unknown card"))

    if device.classroom_id is None:
        return _store(db, event, _status(DEVICE_ERROR, "No classroom"))

    runtime = get_runtime(db)
    now = utcnow()
    session = VerificationSession(
        student_id=student.id,
        device_node_id=device.id,
        card_uid=uid,
        status="pending",
        created_at=now,
        expires_at=now + timedelta(seconds=runtime.verification_session_seconds),
        result_code=VERIFICATION_PENDING,
        result_message="Look at camera",
        attendance_created=False,
    )
    db.add(session)
    db.flush()
    return _store(
        db,
        event,
        DeviceStatusOut(
            status="pending",
            result_code=VERIFICATION_PENDING,
            display_message="Look at camera",
            session_id=session.id,
            expires_at=session.expires_at,
            attendance_created=False,
        ),
    )


def get_device_status(db: Session, session_id: int, device_node_id: int | None = None) -> DeviceStatusOut:
    session = _session(db, session_id)
    if device_node_id is not None and session.device_node_id != device_node_id:
        raise AppError("Session not found", 404)
    if session.status == "pending" and _expired(session):
        return _complete(db, session, SESSION_EXPIRED, "Session expired")
    return _from_session(session)


def staff_status(db: Session, session_id: int) -> dict:
    session = _session(db, session_id)
    if session.status == "pending" and _expired(session):
        _complete(db, session, SESSION_EXPIRED, "Session expired")
        session = _session(db, session_id)
    device = db.get(DeviceNode, session.device_node_id)
    base = _from_session(session).model_dump()
    base.update(
        {
            "student_id": session.student_id,
            "device_id": device.device_id if device else None,
            "card_uid": session.card_uid,
            "face_similarity": session.face_similarity,
            "result_message": session.result_message,
            "created_at": session.created_at,
            "completed_at": session.completed_at,
        }
    )
    return base


def submit_image(db: Session, session_id: int, image_bytes: bytes, filename: str | None, content_type: str | None, device_node_id: int | None = None) -> DeviceStatusOut:
    session = _session(db, session_id)
    if device_node_id is not None and session.device_node_id != device_node_id:
        raise AppError("Session not found", 404)
    if session.status != "pending":
        return _from_session(session)
    if _expired(session):
        return _complete(db, session, SESSION_EXPIRED, "Session expired")
    runtime = get_runtime(db)
    try:
        image = decode_image(image_bytes, runtime.max_image_bytes, filename, content_type)
    except ImageRejected as exc:
        message = "Image too large" if exc.status_code == 413 else "Invalid image"
        return _complete(db, session, CAMERA_ERROR, message)
    return _recognize(db, session, image, runtime)


async def capture_and_verify(db: Session, session_id: int, device_node_id: int | None = None) -> DeviceStatusOut:
    session = _session(db, session_id)
    if device_node_id is not None and session.device_node_id != device_node_id:
        raise AppError("Session not found", 404)
    if session.status != "pending":
        return _from_session(session)
    if _expired(session):
        return _complete(db, session, SESSION_EXPIRED, "Session expired")
    runtime = get_runtime(db)
    device = db.get(DeviceNode, session.device_node_id)
    url = device.camera_capture_url if device else None
    timeout = runtime.camera_timeout_seconds
    max_bytes = runtime.max_image_bytes
    delay_ms = runtime.camera_capture_delay_ms
    db.commit()
    if delay_ms > 0:
        await asyncio.sleep(delay_ms / 1000)
    session = _session(db, session_id)
    if session.status != "pending":
        return _from_session(session)
    if _expired(session):
        return _complete(db, session, SESSION_EXPIRED, "Session expired")
    try:
        data = capture_frame(url, timeout, max_bytes)
    except CameraError as exc:
        message = exc.message if exc.message in _CAMERA_MESSAGES else "Camera error"
        return _complete(db, session, CAMERA_ERROR, message)
    try:
        image = decode_image(data, max_bytes, None, None)
    except ImageRejected:
        return _complete(db, session, CAMERA_ERROR, "Invalid image")
    return _recognize(db, session, image, get_runtime(db))


def _recognize(db: Session, session: VerificationSession, image, runtime) -> DeviceStatusOut:
    if _expired(session):
        return _complete(db, session, SESSION_EXPIRED, "Session expired")
    adapter = get_recognition_adapter()
    status = adapter.status()
    if not status.operational:
        return _complete(db, session, DEVICE_ERROR, "Device error")
    # Only the RFID-selected student's templates are loaded. There is no gallery search.
    templates = _templates_for_student(db, session.student_id, adapter.model_name)
    outcome = adapter.verify(
        image,
        templates,
        runtime.sface_cosine_threshold,
        runtime.min_face_size_px,
        runtime.min_blur_variance,
    )
    if outcome.status == "match":
        return _record_attendance(db, session, outcome.score)
    if outcome.status == "mismatch":
        return _complete(db, session, FACE_MISMATCH, outcome.message or "Face mismatch", score=outcome.score)
    mapped = {
        "no_face": (NO_FACE_DETECTED, outcome.message or "No face detected"),
        "too_small": (NO_FACE_DETECTED, outcome.message or "Face too small"),
        "poor_quality": (NO_FACE_DETECTED, outcome.message or "Poor face image"),
        "multiple_faces": (MULTIPLE_FACES_DETECTED, outcome.message or "Multiple faces"),
    }
    code, message = mapped.get(outcome.status, (DEVICE_ERROR, outcome.message or "Device error"))
    return _complete(db, session, code, message, score=outcome.score)


def _templates_for_student(db: Session, student_id: int, model_name: str) -> list[TemplateView]:
    rows = db.scalars(
        select(FaceTemplate).where(
            FaceTemplate.student_id == student_id,
            FaceTemplate.is_active.is_(True),
            FaceTemplate.model_name == model_name,
        )
    ).all()
    views: list[TemplateView] = []
    for row in rows:
        try:
            raw = decrypt_embedding(row.encrypted_embedding)
        except ValueError:
            continue
        views.append(TemplateView(template_id=row.id, student_id=row.student_id, embedding=raw))
    return views


def _record_attendance(db: Session, session: VerificationSession, score: float | None) -> DeviceStatusOut:
    if _expired(session):
        return _complete(db, session, SESSION_EXPIRED, "Session expired", score=score)
    device = db.get(DeviceNode, session.device_node_id)
    if device is None or device.classroom_id is None:
        return _complete(db, session, DEVICE_ERROR, "No classroom", score=score)
    now = utcnow()
    runtime = get_runtime(db)
    key = period_key(now, runtime.school_timezone)
    existing = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.student_id == session.student_id,
            AttendanceRecord.classroom_id == device.classroom_id,
            AttendanceRecord.period_key == key,
        )
    )
    if existing is not None:
        return _complete(db, session, ALREADY_MARKED, "Already marked", score=score)
    record = AttendanceRecord(
        student_id=session.student_id,
        classroom_id=device.classroom_id,
        device_node_id=device.id,
        attendance_date=local_date(now, runtime.school_timezone),
        attendance_time=now,
        period_key=key,
        status="present",
        verification_method="rfid_face",
        face_similarity=score,
        created_at=now,
    )
    try:
        with db.begin_nested():
            db.add(record)
            db.flush()
    except IntegrityError:
        return _complete(db, session, ALREADY_MARKED, "Already marked", score=score)
    write_audit(
        db,
        None,
        "attendance.verified",
        "attendance",
        record.id,
        {"student_id": session.student_id, "classroom_id": device.classroom_id, "method": "rfid_face"},
    )
    return _complete(db, session, FACE_VERIFIED, "Attendance OK", score=score, attendance_created=True)


def _session(db: Session, session_id: int) -> VerificationSession:
    session = db.get(VerificationSession, session_id)
    if session is None:
        raise AppError("Session not found", 404)
    return session


def _expired(session: VerificationSession) -> bool:
    expires = as_utc(session.expires_at)
    return expires is None or expires <= utcnow()


def _complete(db: Session, session: VerificationSession, code: str, message: str, score: float | None = None, attendance_created: bool = False) -> DeviceStatusOut:
    session.status = "completed"
    session.completed_at = utcnow()
    session.result_code = code
    session.result_message = display_for(code, message)
    session.face_similarity = score
    session.attendance_created = attendance_created
    db.commit()
    return _from_session(session)


def _from_session(session: VerificationSession) -> DeviceStatusOut:
    code = session.result_code or VERIFICATION_PENDING
    return DeviceStatusOut(
        status="pending" if session.status == "pending" else "completed",
        result_code=code,
        display_message=session.result_message or display_for(code),
        session_id=session.id,
        expires_at=session.expires_at,
        attendance_created=bool(session.attendance_created),
    )


def _status(code: str, message: str) -> DeviceStatusOut:
    return DeviceStatusOut(
        status="completed",
        result_code=code,
        display_message=display_for(code, message),
        session_id=None,
        expires_at=None,
        attendance_created=False,
    )


def _store(db: Session, event: DeviceEvent, result: DeviceStatusOut) -> DeviceStatusOut:
    event.processing_status = "completed"
    event.result_code = result.result_code
    event.response_json = result.model_dump_json()
    db.commit()
    return result
