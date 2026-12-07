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
    AMBIGUOUS_SESSION,
    CAMERA_ERROR,
    CONSENT_PURPOSE,
    CLASSROOM_MISMATCH,
    DEVICE_ERROR,
    FACE_MISMATCH,
    FACE_VERIFIED,
    NO_FACE_TEMPLATE,
    MULTIPLE_FACES_DETECTED,
    NO_ACTIVE_SESSION,
    NO_FACE_DETECTED,
    SESSION_CLOSED,
    SESSION_EXPIRED,
    STUDENT_NOT_ENROLLED,
    STUDENT_NOT_FOUND,
    VERIFICATION_PENDING,
    display_for,
)
from app.core.security import decrypt_embedding
from app.core.timeutil import as_utc, format_local, local_date, utcnow
from app.core.uid import normalize_card_uid
from app.devices.cameras import CameraError, capture_frame, decode_image
from app.models import (
    AttendanceRecord,
    AttendanceSession,
    BiometricConsent,
    Classroom,
    Course,
    DeviceEvent,
    DeviceNode,
    FaceTemplate,
    RFIDCard,
    SchoolClass,
    Student,
    VerificationSession,
)
from app.recognition.base import TemplateView
from app.recognition.factory import get_recognition_adapter
from app.schemas.dto import DeviceStatusOut
from app.services.academic import resolve_session_program, student_matches_session
from app.services.face_service import has_enrolled_face
from app.services.audit import write_audit
from app.services.runtime import get_runtime

_CAMERA_MESSAGES = {"Camera not configured", "Camera error", "Image too large", "Invalid image"}


def process_scan(
    db: Session,
    device_node_id: int,
    event_id: str,
    card_uid: str,
    *,
    source: str = "device",
    actor_user_id: int | None = None,
) -> DeviceStatusOut:
    # Official attendance time is this server clock. Client or device clocks are not accepted.
    scanned_at = utcnow()
    device = db.get(DeviceNode, device_node_id)
    if device is None or not device.is_active:
        raise AppError("Device authentication failed", 401)
    # A laptop simulation is not a device call. last_seen_at moves only for a real device request.
    if source != "development_simulation":
        device.last_seen_at = scanned_at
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
        event_type="rfid_simulation" if source == "development_simulation" else "rfid_scan",
        processing_status="processing",
        created_at=scanned_at,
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
        return _store(db, event, _status(STUDENT_NOT_FOUND, "Unknown card", scanned_at), actor_user_id, source, uid, None, None)

    if device.classroom_id is None:
        return _store(db, event, _status(DEVICE_ERROR, "No classroom", scanned_at), actor_user_id, source, uid, student.id, None)

    runtime = get_runtime(db)
    academic, problem, problem_message = _resolve_open_session(db, device, scanned_at, runtime.school_timezone)
    if problem is not None:
        return _store(db, event, _status(problem, problem_message, scanned_at), actor_user_id, source, uid, student.id, None)
    assert academic is not None
    if academic.classroom_id != device.classroom_id:
        return _store(
            db,
            event,
            _status(CLASSROOM_MISMATCH, "Wrong classroom", scanned_at),
            actor_user_id,
            source,
            uid,
            student.id,
            academic.id,
        )
    course = db.get(Course, academic.course_id)
    school_class = db.get(SchoolClass, academic.school_class_id)
    enrolled = student_matches_session(db, student.id, academic.course_id, academic.school_class_id)
    if not enrolled:
        return _store(
            db,
            event,
            _status(STUDENT_NOT_ENROLLED, _enrollment_message(school_class, course), scanned_at),
            actor_user_id,
            source,
            uid,
            student.id,
            academic.id,
        )
    already = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.student_id == student.id,
            AttendanceRecord.attendance_session_id == academic.id,
        )
    )
    if already is not None:
        return _store(
            db, event, _status(ALREADY_MARKED, "Already marked", scanned_at), actor_user_id, source, uid, student.id, academic.id
        )

    session = VerificationSession(
        student_id=student.id,
        device_node_id=device.id,
        card_uid=uid,
        rfid_scanned_at=scanned_at,
        attendance_session_id=academic.id,
        status="pending",
        created_at=scanned_at,
        expires_at=scanned_at + timedelta(seconds=runtime.verification_session_seconds),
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
            scanned_at=scanned_at,
        ),
        actor_user_id,
        source,
        uid,
        student.id,
        academic.id,
    )


def get_device_status(db: Session, session_id: int, device_node_id: int | None = None) -> DeviceStatusOut:
    session = _session(db, session_id)
    if device_node_id is not None and session.device_node_id != device_node_id:
        raise AppError("Session not found", 404)
    if session.status == "pending" and _expired(session):
        return _complete(db, session, SESSION_EXPIRED, "Session expired")
    return _from_session(db, session)


def staff_status(db: Session, session_id: int) -> dict:
    session = _session(db, session_id)
    if session.status == "pending" and _expired(session):
        _complete(db, session, SESSION_EXPIRED, "Session expired")
        session = _session(db, session_id)
    device = db.get(DeviceNode, session.device_node_id)
    student = db.get(Student, session.student_id)
    runtime = get_runtime(db)
    academic = db.get(AttendanceSession, session.attendance_session_id) if session.attendance_session_id else None
    course = db.get(Course, academic.course_id) if academic else None
    school_class = db.get(SchoolClass, academic.school_class_id) if academic else None
    room = db.get(Classroom, academic.classroom_id) if academic else None
    scanned = session.rfid_scanned_at or session.created_at
    base = _from_session(db, session).model_dump()
    base.update(
        {
            "student_id": session.student_id,
            "student_number": student.student_number if student else None,
            "student_name": f"{student.first_name} {student.last_name}" if student else None,
            "device_id": device.device_id if device else None,
            "card_uid": session.card_uid,
            "face_similarity": session.face_similarity,
            "result_message": session.result_message,
            "created_at": session.created_at,
            "completed_at": session.completed_at,
            "rfid_scanned_at": scanned,
            "rfid_scanned_at_local": format_local(scanned, runtime.school_timezone),
            "attendance_session_id": session.attendance_session_id,
            "course_name": course.name if course else None,
            "course_code": course.code if course else None,
            "school_class_name": school_class.name if school_class else None,
            "school_class_code": school_class.code if school_class else None,
            "classroom_name": room.name if room else None,
            "face_enrolled": has_enrolled_face(db, session.student_id),
        }
    )
    return base


def submit_image(db: Session, session_id: int, image_bytes: bytes, filename: str | None, content_type: str | None, device_node_id: int | None = None) -> DeviceStatusOut:
    session = _session(db, session_id)
    if device_node_id is not None and session.device_node_id != device_node_id:
        raise AppError("Session not found", 404)
    if session.status != "pending":
        return _from_session(db, session)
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
        return _from_session(db, session)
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
        return _from_session(db, session)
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
    if outcome.status == "no_template" or (outcome.status == "mismatch" and (outcome.message or "") in {"No face template", "No enrolled face"}):
        return _complete(db, session, NO_FACE_TEMPLATE, "No enrolled face", score=outcome.score)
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
    # Defence in depth: a template is usable only while an ACTIVE consent for this purpose exists.
    # Revocation deletes the templates as well, but this check means a revoked consent stops
    # matching even if a template row were somehow left behind.
    consent = db.scalar(
        select(BiometricConsent.id).where(
            BiometricConsent.student_id == student_id,
            BiometricConsent.is_active.is_(True),
            BiometricConsent.purpose == CONSENT_PURPOSE,
        ).limit(1)
    )
    if consent is None:
        return []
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
    academic = db.get(AttendanceSession, session.attendance_session_id) if session.attendance_session_id else None
    if academic is None or academic.status != "open":
        return _complete(db, session, SESSION_CLOSED, "Session closed", score=score)
    if academic.classroom_id != device.classroom_id:
        return _complete(db, session, CLASSROOM_MISMATCH, "Wrong classroom", score=score)
    enrolled = student_matches_session(db, session.student_id, academic.course_id, academic.school_class_id)
    course = db.get(Course, academic.course_id)
    school_class = db.get(SchoolClass, academic.school_class_id)
    if not enrolled:
        return _complete(db, session, STUDENT_NOT_ENROLLED, _enrollment_message(school_class, course), score=score)
    official = as_utc(session.rfid_scanned_at) or as_utc(session.created_at) or utcnow()
    verified_at = utcnow()
    runtime = get_runtime(db)
    key = f"session:{academic.id}"
    existing = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.student_id == session.student_id,
            AttendanceRecord.attendance_session_id == academic.id,
        )
    )
    if existing is not None:
        return _complete(db, session, ALREADY_MARKED, "Already marked", score=score)
    late = official > as_utc(academic.starts_at) + timedelta(minutes=runtime.late_grace_minutes)
    record = AttendanceRecord(
        student_id=session.student_id,
        classroom_id=academic.classroom_id,
        device_node_id=device.id,
        attendance_session_id=academic.id,
        course_id=academic.course_id,
        school_class_id=academic.school_class_id,
        attendance_date=local_date(official, runtime.school_timezone),
        attendance_time=official,
        rfid_scanned_at=official,
        verified_at=verified_at,
        recorded_at=utcnow(),
        period_key=key,
        status="late" if late else "present",
        is_late=late,
        verification_method="rfid_face",
        face_similarity=score,
        created_at=verified_at,
    )
    try:
        with db.begin_nested():
            db.add(record)
            db.flush()
            record.recorded_at = utcnow()
    except IntegrityError:
        return _complete(db, session, ALREADY_MARKED, "Already marked", score=score)
    write_audit(
        db,
        None,
        "attendance.verified",
        "attendance",
        record.id,
        {
            "student_id": session.student_id,
            "classroom_id": academic.classroom_id,
            "attendance_session_id": academic.id,
            "course_id": academic.course_id,
            "method": "rfid_face",
            "is_late": late,
        },
    )
    return _complete(db, session, FACE_VERIFIED, "Attendance OK", score=score, attendance_created=True)


def _resolve_open_session(db: Session, device: DeviceNode, scanned_at, zone_name: str):
    from app.services.sessions import sync_timetable_sessions

    sync_timetable_sessions(db, scanned_at)
    opens = db.scalars(
        select(AttendanceSession).where(
            AttendanceSession.classroom_id == device.classroom_id,
            AttendanceSession.status == "open",
        )
    ).all()
    if len(opens) > 1:
        return None, AMBIGUOUS_SESSION, "Ambiguous class"
    if len(opens) == 1:
        return opens[0], None, None
    today = local_date(scanned_at, zone_name)
    closed = db.scalar(
        select(AttendanceSession.id).where(
            AttendanceSession.classroom_id == device.classroom_id,
            AttendanceSession.session_date == today,
            AttendanceSession.status == "closed",
        )
    )
    if closed is not None:
        return None, SESSION_CLOSED, "Session closed"
    return None, NO_ACTIVE_SESSION, "No open session"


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
    return _from_session(db, session)


def _place(db: Session, device: DeviceNode | None, academic: AttendanceSession | None):
    class_code = None
    course_name = None
    room_name = None
    if academic is not None:
        course = db.get(Course, academic.course_id)
        school_class = db.get(SchoolClass, academic.school_class_id)
        room = db.get(Classroom, academic.classroom_id) if academic.classroom_id else None
        return (
            school_class.code if school_class else None,
            course.name if course else None,
            room.name if room else None,
        )
    if device is not None and device.classroom_id:
        room = db.get(Classroom, device.classroom_id)
        room_name = room.name if room else None
        classes = db.scalars(select(SchoolClass).where(SchoolClass.classroom_id == device.classroom_id)).all()
        if len(classes) == 1:
            class_code = classes[0].code
    return class_code, course_name, room_name


def _context(db: Session, device: DeviceNode | None, student: Student | None, academic: AttendanceSession | None) -> dict:
    enrolled = None
    program_name = None
    program_note = None
    if academic is not None:
        if student is not None:
            enrolled = bool(student_matches_session(db, student.id, academic.course_id, academic.school_class_id))
        course = db.get(Course, academic.course_id)
        school_class = db.get(SchoolClass, academic.school_class_id)
        resolution = resolve_session_program(db, course, school_class, student, enrolled)
        program_name = resolution.program_name
        program_note = resolution.program_note
    class_code, course_name, room_name = _place(db, device, academic)
    name = f"{student.first_name} {student.last_name}".strip() if student else None
    return {
        "student_name": name or None,
        "student_number": student.student_number if student else None,
        "enrolled": enrolled,
        "school_class_code": class_code,
        "course_name": course_name,
        "room_name": room_name,
        "program_name": program_name,
        "program_note": program_note,
        "face_enrolled": has_enrolled_face(db, student.id) if student is not None else None,
    }


def _apply_context(result: DeviceStatusOut, ctx: dict, *, pending: bool) -> DeviceStatusOut:
    return result.model_copy(
        update={
            **ctx,
            "state": result.status,
            "face_verification_required": pending,
            "image_required": pending,
        }
    )


def _from_session(db: Session, session: VerificationSession) -> DeviceStatusOut:
    code = session.result_code or VERIFICATION_PENDING
    status = "pending" if session.status == "pending" else "completed"
    base = DeviceStatusOut(
        status=status,
        result_code=code,
        display_message=session.result_message or display_for(code),
        session_id=session.id,
        expires_at=session.expires_at,
        attendance_created=bool(session.attendance_created),
        scanned_at=as_utc(session.rfid_scanned_at or session.created_at),
    )
    student = db.get(Student, session.student_id)
    academic = db.get(AttendanceSession, session.attendance_session_id) if session.attendance_session_id else None
    device = db.get(DeviceNode, session.device_node_id)
    pending = status == "pending" and code == VERIFICATION_PENDING and not _expired(session)
    return _apply_context(base, _context(db, device, student, academic), pending=pending)


def _enrollment_message(school_class: SchoolClass | None, course: Course | None) -> str:
    class_code = school_class.code if school_class is not None else "this class"
    course_name = course.name if course is not None else "this course"
    return f"Not enrolled in {class_code} for {course_name}"


def _status(code: str, message: str, scanned_at=None) -> DeviceStatusOut:
    return DeviceStatusOut(
        status="completed",
        result_code=code,
        display_message=display_for(code, message),
        session_id=None,
        expires_at=None,
        attendance_created=False,
        scanned_at=as_utc(scanned_at) if scanned_at is not None else None,
    )


def _store(
    db: Session,
    event: DeviceEvent,
    result: DeviceStatusOut,
    actor_user_id: int | None = None,
    source: str = "device",
    card_uid: str | None = None,
    student_id: int | None = None,
    attendance_session_id: int | None = None,
) -> DeviceStatusOut:
    device = db.get(DeviceNode, event.device_node_id)
    student = db.get(Student, student_id) if student_id else None
    academic = db.get(AttendanceSession, attendance_session_id) if attendance_session_id else None
    pending = result.status == "pending" and result.result_code == VERIFICATION_PENDING
    result = _apply_context(result, _context(db, device, student, academic), pending=pending)
    event.processing_status = "completed"
    event.result_code = result.result_code
    event.response_json = result.model_dump_json()
    write_audit(
        db,
        actor_user_id,
        "rfid.scan",
        "device_event",
        event.id,
        {
            "result_code": result.result_code,
            "source": source,
            "card_uid": card_uid,
            "student_id": student_id,
            "attendance_session_id": attendance_session_id,
            "device_node_id": event.device_node_id,
        },
    )
    db.commit()
    return result
