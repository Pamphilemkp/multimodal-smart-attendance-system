"""Attendance queries, CSV export, and explicit manual override."""

from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.result_codes import (
    AMBIGUOUS_SESSION,
    CLASSROOM_MISMATCH,
    FAILURE_CODES,
    NO_ACTIVE_SESSION,
    SESSION_CLOSED,
    STUDENT_NOT_ENROLLED,
    STUDENT_NOT_FOUND,
)
from app.core.timeutil import as_utc, day_bounds, format_local, local_date, utcnow
from app.models import (
    AttendanceRecord,
    AttendanceSession,
    Classroom,
    Course,
    DeviceEvent,
    DeviceNode,
    SchoolClass,
    Student,
    User,
    VerificationSession,
)
from app.services.academic import student_matches_session
from app.services.audit import write_audit
from app.services.listing import paginate_rows
from app.services.runtime import get_runtime

_SCAN_EVENT_CODES = {
    STUDENT_NOT_FOUND,
    NO_ACTIVE_SESSION,
    STUDENT_NOT_ENROLLED,
    SESSION_CLOSED,
    CLASSROOM_MISMATCH,
    AMBIGUOUS_SESSION,
}
_CORRECTION_STATUSES = {"present", "late", "absent", "excused"}


def manual_attendance(
    db: Session,
    student_id: int,
    classroom_id: int,
    reason: str,
    attendance_date: date | None,
    actor: User,
    attendance_session_id: int | None = None,
) -> dict:
    student = db.get(Student, student_id)
    if student is None or not student.is_active:
        raise AppError("Student not found", 404)
    room = db.get(Classroom, classroom_id)
    if room is None or not room.is_active:
        raise AppError("Classroom not found", 404)
    cleaned = reason.strip()
    if len(cleaned) < 8:
        raise AppError("A reason of at least 8 characters is required", 422)
    runtime = get_runtime(db)
    now = utcnow()
    session = None
    course_id = None
    school_class_id = None
    if attendance_session_id is not None:
        session = db.get(AttendanceSession, attendance_session_id)
        if session is None:
            raise AppError("Attendance session not found", 404)
        if session.classroom_id != classroom_id:
            raise AppError("The session is not in that classroom", 409)
        if session.status not in {"open", "closed"}:
            raise AppError("Attendance can only be added to an open or closed session", 409)
        if not student_matches_session(db, student_id, session.course_id, session.school_class_id):
            raise AppError("The student is not enrolled in this class and course", 409)
        course_id = session.course_id
        school_class_id = session.school_class_id
        local_day = session.session_date
        key = f"session:{session.id}"
        existing = db.scalar(
            select(AttendanceRecord).where(
                AttendanceRecord.student_id == student_id,
                AttendanceRecord.attendance_session_id == session.id,
            )
        )
    else:
        local_day = attendance_date or local_date(now, runtime.school_timezone)
        key = local_day.isoformat()
        existing = db.scalar(
            select(AttendanceRecord).where(
                AttendanceRecord.student_id == student_id,
                AttendanceRecord.classroom_id == classroom_id,
                AttendanceRecord.period_key == key,
            )
        )
    if existing is not None:
        raise AppError("Already marked", 409)
    record = AttendanceRecord(
        student_id=student_id,
        classroom_id=classroom_id,
        device_node_id=None,
        attendance_session_id=session.id if session else None,
        course_id=course_id,
        school_class_id=school_class_id,
        attendance_date=local_day,
        attendance_time=now,
        rfid_scanned_at=None,
        verified_at=None,
        recorded_at=now,
        period_key=key,
        status="present",
        is_late=False,
        verification_method="manual_override",
        face_similarity=None,
        manual_reason=cleaned,
        created_by_user_id=actor.id,
        created_at=now,
    )
    try:
        with db.begin_nested():
            db.add(record)
            db.flush()
    except IntegrityError as exc:
        raise AppError("Already marked", 409) from exc
    write_audit(
        db,
        actor.id,
        "attendance.manual_override",
        "attendance",
        record.id,
        {
            "student_id": student_id,
            "classroom_id": classroom_id,
            "attendance_session_id": session.id if session else None,
            "reason": cleaned,
        },
    )
    db.commit()
    db.refresh(record)
    return _one(db, record)


def list_attendance(db: Session, filters: dict, page: int, page_size: int):
    runtime = get_runtime(db)
    stmt = _filtered(db, filters).order_by(AttendanceRecord.attendance_time.desc())
    rows, total, page, page_size, pages = paginate_rows(db, stmt, page, page_size)
    return [_pack(runtime.school_timezone, *row) for row in rows], total, page, page_size, pages


def correct_attendance(db: Session, record_id: int, status: str, reason: str, actor: User) -> dict:
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise AppError("Attendance record not found", 404)
    if actor.role != "administrator":
        raise AppError("Administrator permission is required", 403)
    cleaned = reason.strip()
    if len(cleaned) < 8:
        raise AppError("A reason of at least 8 characters is required", 422)
    if status not in _CORRECTION_STATUSES:
        raise AppError("Status must be present, late, absent, or excused", 422)
    previous = record.status
    official = as_utc(record.rfid_scanned_at)
    if record.original_status is None:
        record.original_status = previous
    record.status = status
    record.is_late = status == "late"
    record.correction_reason = cleaned
    record.corrected_at = utcnow()
    record.corrected_by_user_id = actor.id
    if official is not None:
        record.rfid_scanned_at = official
    write_audit(
        db,
        actor.id,
        "attendance.corrected",
        "attendance",
        record.id,
        {
            "student_id": record.student_id,
            "previous_status": previous,
            "status": status,
            "reason": cleaned,
            "attendance_session_id": record.attendance_session_id,
        },
    )
    db.commit()
    db.refresh(record)
    return _one(db, record)


def get_attendance(db: Session, record_id: int) -> dict:
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise AppError("Attendance record not found", 404)
    return _one(db, record)


def today_summary(db: Session) -> dict:
    runtime = get_runtime(db)
    today = local_date(utcnow(), runtime.school_timezone)
    verified = _count_method(db, today, "rfid_face")
    manual = _count_method(db, today, "manual_override")
    failed = _failed_count(db, today, runtime.school_timezone)
    late = int(
        db.scalar(
            select(func.count()).select_from(AttendanceRecord).where(
                AttendanceRecord.attendance_date == today,
                AttendanceRecord.is_late.is_(True),
            )
        )
        or 0
    )
    rooms = db.scalars(select(Classroom).where(Classroom.is_active.is_(True)).order_by(Classroom.code)).all()
    by_classroom = []
    for room in rooms:
        count = db.scalar(
            select(func.count()).select_from(AttendanceRecord).where(
                AttendanceRecord.classroom_id == room.id,
                AttendanceRecord.attendance_date == today,
            )
        ) or 0
        by_classroom.append({"classroom_id": room.id, "code": room.code, "name": room.name, "count": int(count)})
    return {
        "date": today,
        "timezone": runtime.school_timezone,
        "verified_count": verified,
        "manual_count": manual,
        "failed_attempts": failed,
        "late_count": late,
        "by_classroom": by_classroom,
    }


def daily_report(db: Session, report_date: date) -> dict:
    summary_rooms = []
    rooms = db.scalars(select(Classroom).order_by(Classroom.code)).all()
    for room in rooms:
        verified = db.scalar(
            select(func.count()).select_from(AttendanceRecord).where(
                AttendanceRecord.classroom_id == room.id,
                AttendanceRecord.attendance_date == report_date,
                AttendanceRecord.verification_method == "rfid_face",
            )
        ) or 0
        manual = db.scalar(
            select(func.count()).select_from(AttendanceRecord).where(
                AttendanceRecord.classroom_id == room.id,
                AttendanceRecord.attendance_date == report_date,
                AttendanceRecord.verification_method == "manual_override",
            )
        ) or 0
        summary_rooms.append(
            {"classroom_id": room.id, "code": room.code, "name": room.name, "verified": int(verified), "manual": int(manual)}
        )
    return {"date": report_date, "classrooms": summary_rooms}


def classroom_report(db: Session, classroom_id: int, report_date: date) -> dict:
    room = db.get(Classroom, classroom_id)
    if room is None:
        raise AppError("Classroom not found", 404)
    items, total, page, page_size, pages = list_attendance(
        db, {"classroom_id": classroom_id, "date_from": report_date, "date_to": report_date}, 1, 200
    )
    return {"classroom": {"id": room.id, "code": room.code, "name": room.name}, "date": report_date, "total": total, "items": items}


def student_history(db: Session, student_id: int, page: int, page_size: int):
    student = db.get(Student, student_id)
    if student is None:
        raise AppError("Student not found", 404)
    items, total, page, page_size, pages = list_attendance(db, {"student_id": student_id}, page, page_size)
    return {
        "student": {"id": student.id, "student_number": student.student_number, "name": f"{student.first_name} {student.last_name}"},
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def export_csv(db: Session, filters: dict) -> str:
    runtime = get_runtime(db)
    stmt = _filtered(db, filters).order_by(AttendanceRecord.attendance_time.desc()).limit(10000)
    rows = db.execute(stmt).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "attendance_date",
            "attendance_time_local",
            "timezone",
            "student_number",
            "student_name",
            "department",
            "classroom_code",
            "classroom_name",
            "device_id",
            "verification_method",
            "status",
            "is_late",
            "course_code",
            "school_class_code",
            "rfid_scanned_at_local",
            "verified_at_local",
            "recorded_at_local",
            "attendance_session_id",
            "face_similarity",
            "record_id",
        ]
    )
    for record, student, room, device in rows:
        writer.writerow(
            [
                record.attendance_date.isoformat(),
                format_local(record.attendance_time, runtime.school_timezone),
                runtime.school_timezone,
                student.student_number,
                f"{student.first_name} {student.last_name}",
                student.class_name,
                room.code,
                room.name,
                device.device_id if device else "",
                record.verification_method,
                record.status,
                "yes" if record.is_late else "no",
                _code(db, Course, record.course_id),
                _code(db, SchoolClass, record.school_class_id),
                format_local(record.rfid_scanned_at, runtime.school_timezone) if record.rfid_scanned_at else "",
                format_local(record.verified_at, runtime.school_timezone) if record.verified_at else "",
                format_local(record.recorded_at or record.created_at, runtime.school_timezone),
                "" if record.attendance_session_id is None else record.attendance_session_id,
                "" if record.face_similarity is None else f"{record.face_similarity:.6f}",
                record.id,
            ]
        )
    return buffer.getvalue()


def failure_page(db: Session, page: int, page_size: int, report_date: date | None = None):
    runtime = get_runtime(db)
    items = _failure_rows(db, runtime.school_timezone, report_date)
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    total = len(items)
    start = (page - 1) * page_size
    chunk = items[start : start + page_size]
    pages = (total + page_size - 1) // page_size if total else 0
    return chunk, total, page, page_size, pages


def _filtered(db: Session, filters: dict):
    stmt = (
        select(AttendanceRecord, Student, Classroom, DeviceNode)
        .join(Student, Student.id == AttendanceRecord.student_id)
        .join(Classroom, Classroom.id == AttendanceRecord.classroom_id)
        .outerjoin(DeviceNode, DeviceNode.id == AttendanceRecord.device_node_id)
    )
    if filters.get("student_id"):
        stmt = stmt.where(AttendanceRecord.student_id == filters["student_id"])
    if filters.get("classroom_id"):
        stmt = stmt.where(AttendanceRecord.classroom_id == filters["classroom_id"])
    if filters.get("device_id"):
        stmt = stmt.where(DeviceNode.device_id == filters["device_id"])
    if filters.get("method"):
        stmt = stmt.where(AttendanceRecord.verification_method == filters["method"])
    if filters.get("source") == "physical":
        stmt = stmt.where(DeviceNode.device_mode == "physical")
    elif filters.get("source") == "simulation":
        stmt = stmt.where(DeviceNode.device_mode == "simulation")
    elif filters.get("source") == "manual":
        stmt = stmt.where(AttendanceRecord.device_node_id.is_(None))
    if filters.get("date_from"):
        stmt = stmt.where(AttendanceRecord.attendance_date >= filters["date_from"])
    if filters.get("date_to"):
        stmt = stmt.where(AttendanceRecord.attendance_date <= filters["date_to"])
    if filters.get("on_date"):
        stmt = stmt.where(AttendanceRecord.attendance_date == filters["on_date"])
    if filters.get("course_id"):
        stmt = stmt.where(AttendanceRecord.course_id == filters["course_id"])
    if filters.get("school_class_id"):
        stmt = stmt.where(AttendanceRecord.school_class_id == filters["school_class_id"])
    if filters.get("status"):
        stmt = stmt.where(AttendanceRecord.status == filters["status"])
    if filters.get("attendance_session_id"):
        stmt = stmt.where(AttendanceRecord.attendance_session_id == filters["attendance_session_id"])
    if filters.get("teacher_user_id"):
        stmt = stmt.join(AttendanceSession, AttendanceSession.id == AttendanceRecord.attendance_session_id).where(
            AttendanceSession.teacher_user_id == filters["teacher_user_id"]
        )
    return stmt


def _one(db: Session, record: AttendanceRecord) -> dict:
    runtime = get_runtime(db)
    student = db.get(Student, record.student_id)
    room = db.get(Classroom, record.classroom_id)
    device = db.get(DeviceNode, record.device_node_id) if record.device_node_id else None
    return _pack(runtime.school_timezone, record, student, room, device)


def _pack(zone_name: str, record: AttendanceRecord, student: Student, room: Classroom, device: DeviceNode | None) -> dict:
    official = record.rfid_scanned_at or record.attendance_time
    return {
        "id": record.id,
        "student_id": record.student_id,
        "student_number": student.student_number,
        "student_name": f"{student.first_name} {student.last_name}",
        "class_name": student.class_name,
        "classroom_id": record.classroom_id,
        "classroom_code": room.code,
        "classroom_name": room.name,
        "device_id": device.device_id if device else None,
        "device_name": device.name if device else None,
        "source": ("manual" if device is None else ("simulation" if (device.device_mode or "physical") == "simulation" else "physical")),
        "attendance_date": record.attendance_date,
        "attendance_time": official,
        "attendance_time_local": format_local(official, zone_name),
        "timezone": zone_name,
        "status": record.status,
        "is_late": bool(record.is_late),
        "verification_method": record.verification_method,
        "face_similarity": record.face_similarity,
        "manual_reason": record.manual_reason,
        "created_at": record.created_at,
        "attendance_session_id": record.attendance_session_id,
        "course_id": record.course_id,
        "school_class_id": record.school_class_id,
        "rfid_scanned_at": record.rfid_scanned_at,
        "rfid_scanned_at_local": format_local(record.rfid_scanned_at, zone_name) if record.rfid_scanned_at else None,
        "verified_at": record.verified_at,
        "verified_at_local": format_local(record.verified_at, zone_name) if record.verified_at else None,
        "recorded_at": record.recorded_at or record.created_at,
        "recorded_at_local": format_local(record.recorded_at or record.created_at, zone_name),
        "correction_reason": record.correction_reason,
        "original_status": record.original_status,
    }


def _code(db: Session, model, row_id: int | None) -> str:
    if row_id is None:
        return ""
    row = db.get(model, row_id)
    return getattr(row, "code", "") if row else ""


def _count_method(db: Session, day: date, method: str) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(AttendanceRecord).where(
                AttendanceRecord.attendance_date == day,
                AttendanceRecord.verification_method == method,
            )
        )
        or 0
    )


def _failed_count(db: Session, day: date, zone_name: str) -> int:
    start, end = day_bounds(day, zone_name)
    session_count = db.scalar(
        select(func.count()).select_from(VerificationSession).where(
            VerificationSession.created_at >= start,
            VerificationSession.created_at < end,
            VerificationSession.result_code.in_(FAILURE_CODES - {STUDENT_NOT_FOUND}),
        )
    ) or 0
    unknown = db.scalar(
        select(func.count()).select_from(DeviceEvent).where(
            DeviceEvent.created_at >= start,
            DeviceEvent.created_at < end,
            DeviceEvent.result_code.in_(_SCAN_EVENT_CODES),
        )
    ) or 0
    return int(session_count) + int(unknown)


def _failure_rows(db: Session, zone_name: str, report_date: date | None) -> list[dict]:
    session_stmt = select(VerificationSession).where(VerificationSession.result_code.in_(FAILURE_CODES - {STUDENT_NOT_FOUND}))
    event_stmt = select(DeviceEvent).where(DeviceEvent.result_code.in_(_SCAN_EVENT_CODES))
    if report_date is not None:
        start, end = day_bounds(report_date, zone_name)
        session_stmt = session_stmt.where(VerificationSession.created_at >= start, VerificationSession.created_at < end)
        event_stmt = event_stmt.where(DeviceEvent.created_at >= start, DeviceEvent.created_at < end)
    sessions = db.scalars(session_stmt.order_by(VerificationSession.created_at.desc()).limit(500)).all()
    events = db.scalars(event_stmt.order_by(DeviceEvent.created_at.desc()).limit(500)).all()
    items = []
    for session in sessions:
        device = db.get(DeviceNode, session.device_node_id)
        items.append(
            {
                "source": "verification",
                "created_at": session.created_at,
                "result_code": session.result_code,
                "message": session.result_message,
                "device_id": device.device_id if device else None,
                "student_id": session.student_id,
                "session_id": session.id,
            }
        )
    for event in events:
        device = db.get(DeviceNode, event.device_node_id)
        items.append(
            {
                "source": "rfid",
                "created_at": event.created_at,
                "result_code": event.result_code,
                "message": event.result_code,
                "device_id": device.device_id if device else None,
                "student_id": None,
                "session_id": None,
            }
        )
    items.sort(key=lambda item: item["created_at"], reverse=True)
    return items
