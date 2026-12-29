"""Open and close attendance sessions. Opening a session does not mark anyone present."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.result_codes import SESSION_CLOSED, display_for
from app.core.timeutil import as_utc, combine_local, format_local, local_date, utcnow, weekday_name
from app.models import (
    AttendanceRecord,
    AttendanceSession,
    Classroom,
    Course,
    DeviceNode,
    Enrollment,
    FaceTemplate,
    RFIDCard,
    SchoolClass,
    Student,
    StudentClassAssignment,
    TimetableEntry,
    User,
    VerificationSession,
)
from app.services.academic import require_session_manager, resolve_session_program, room_id_for_class, visible_class_ids
from app.services.audit import write_audit
from app.services.runtime import get_runtime


def open_session(db: Session, actor: User, data) -> tuple[AttendanceSession, bool]:
    """Return the session and whether it was created now.

    A second Start on the same timetable slot returns the session that is already open.
    """
    runtime = get_runtime(db)
    zone = runtime.school_timezone
    today = local_date(utcnow(), zone)
    if data.timetable_entry_id is not None:
        entry = db.get(TimetableEntry, data.timetable_entry_id)
        if entry is None or not entry.is_active:
            raise AppError("Timetable entry not found", 404)
        session_day = data.session_date or today
        if session_day.weekday() != entry.day_of_week:
            raise AppError(f"This lesson is scheduled on {weekday_name(entry.day_of_week)}, not {weekday_name(session_day.weekday())}", 409)
        if entry.valid_from and session_day < entry.valid_from:
            raise AppError("This timetable entry is not valid on that date", 409)
        if entry.valid_until and session_day > entry.valid_until:
            raise AppError("This timetable entry is not valid on that date", 409)
        require_session_manager(db, actor, entry.course_id, entry.school_class_id)
        existing = db.scalar(
            select(AttendanceSession).where(
                AttendanceSession.timetable_entry_id == entry.id,
                AttendanceSession.session_date == session_day,
                AttendanceSession.status.in_(("scheduled", "open", "closed")),
            )
        )
        if existing is not None and existing.status == "open":
            _align_session_room(db, existing)
            db.commit()
            db.refresh(existing)
            return existing, False
        if existing is not None and existing.status == "closed":
            raise AppError("This lesson was already closed for that date", 409)
        if existing is not None and existing.status == "scheduled":
            _align_session_room(db, existing)
            _ensure_no_other_open(db, existing.classroom_id, existing.school_class_id, existing.id)
            _mark_open(db, existing, actor, "attendance_session.opened")
            db.commit()
            db.refresh(existing)
            return existing, False
        room_id = room_id_for_class(db, entry.school_class_id, entry.classroom_id)
        _ensure_no_other_open(db, room_id, entry.school_class_id, None)
        starts = combine_local(session_day, entry.start_time, zone)
        ends = combine_local(session_day, entry.end_time, zone)
        row = _insert(
            db,
            course_id=entry.course_id,
            school_class_id=entry.school_class_id,
            teacher_user_id=entry.teacher_user_id,
            classroom_id=room_id,
            timetable_entry_id=entry.id,
            session_date=session_day,
            starts_at=starts,
            ends_at=ends,
            actor=actor,
            activation_mode="timetable",
            manual_reason=None,
            action="attendance_session.opened",
        )
        return row, True

    if data.course_id is None or data.school_class_id is None:
        raise AppError("Manual activation requires a course and a class", 422)
    reason = (data.manual_reason or "").strip()
    if len(reason) < 8:
        raise AppError("Manual activation requires a reason of at least 8 characters", 422)
    require_session_manager(db, actor, data.course_id, data.school_class_id)
    course = db.get(Course, data.course_id)
    school_class = db.get(SchoolClass, data.school_class_id)
    if course is None or not course.is_active:
        raise AppError("Course not found", 404)
    if school_class is None or not school_class.is_active:
        raise AppError("Class not found", 404)
    room_id = school_class.classroom_id if school_class.classroom_id is not None else data.classroom_id
    if room_id is None:
        raise AppError("Add a room name on this class before opening a session", 422)
    room = db.get(Classroom, room_id)
    if room is None or not room.is_active:
        raise AppError("Room not found", 404)
    session_day = data.session_date or today
    start_clock = data.start_time or _local_clock(utcnow(), zone)
    end_clock = data.end_time or _add_minutes(start_clock, 45)
    if start_clock >= end_clock:
        raise AppError("The end time must be after the start time", 422)
    teacher_id = data.teacher_user_id or (actor.id if actor.role == "teacher" else None)
    if teacher_id is not None:
        teacher = db.get(User, teacher_id)
        if teacher is None or not teacher.is_active:
            raise AppError("Teacher not found", 404)
    _ensure_no_other_open(db, room.id, school_class.id, None)
    row = _insert(
        db,
        course_id=course.id,
        school_class_id=school_class.id,
        teacher_user_id=teacher_id,
        classroom_id=room.id,
        timetable_entry_id=None,
        session_date=session_day,
        starts_at=combine_local(session_day, start_clock, zone),
        ends_at=combine_local(session_day, end_clock, zone),
        actor=actor,
        activation_mode="manual",
        manual_reason=reason,
        action="attendance_session.manual_open",
    )
    return row, True


def close_session(db: Session, actor: User, session_id: int) -> AttendanceSession:
    row = db.get(AttendanceSession, session_id)
    if row is None:
        raise AppError("Attendance session not found", 404)
    require_session_manager(db, actor, row.course_id, row.school_class_id)
    if row.status != "open":
        raise AppError("Only an open session can be closed", 409)
    _close_row(db, row, actor.id, "attendance_session.closed")
    db.commit()
    db.refresh(row)
    return row


def _close_row(db: Session, row: AttendanceSession, actor_id: int | None, action: str) -> int:
    now = utcnow()
    row.status = "closed"
    row.closed_at = now
    row.closed_by_user_id = actor_id
    row.updated_at = now
    pending = db.scalars(
        select(VerificationSession).where(
            VerificationSession.attendance_session_id == row.id,
            VerificationSession.status == "pending",
        )
    ).all()
    for item in pending:
        item.status = "completed"
        item.completed_at = now
        item.result_code = SESSION_CLOSED
        item.result_message = display_for(SESSION_CLOSED)
        item.attendance_created = False
    write_audit(
        db,
        actor_id,
        action,
        "attendance_session",
        row.id,
        {"course_id": row.course_id, "school_class_id": row.school_class_id, "pending_checks": len(pending)},
    )
    return len(pending)


def reopen_session(db: Session, actor: User, session_id: int) -> AttendanceSession:
    """A stopped lesson can be reopened until its timetable end time. It then stays open until someone stops it or the lesson ends."""
    row = db.get(AttendanceSession, session_id)
    if row is None:
        raise AppError("Attendance session not found", 404)
    require_session_manager(db, actor, row.course_id, row.school_class_id)
    if row.status != "closed":
        raise AppError("Only a stopped session can be reopened", 409)
    now = utcnow()
    if as_utc(row.ends_at) <= now:
        raise AppError("The lesson time is over. Open a new manual session instead.", 409)
    _ensure_no_other_open(db, row.classroom_id, row.school_class_id, row.id)
    row.status = "open"
    row.closed_at = None
    row.closed_by_user_id = None
    row.updated_at = now
    write_audit(db, actor.id, "attendance_session.reopened", "attendance_session", row.id, {"course_id": row.course_id, "school_class_id": row.school_class_id})
    db.commit()
    db.refresh(row)
    return row


def sync_timetable_sessions(db: Session, now: datetime | None = None) -> int:
    """Start lessons whose timetable time has come and end timetable lessons whose time is over.

    A lesson that someone stopped is left alone (it can be reopened). Idempotent; returns how many sessions changed.
    """
    from types import SimpleNamespace

    from app.core.config import get_settings

    if not get_settings().auto_timetable_sessions:
        return 0
    now = now or utcnow()
    zone = get_runtime(db).school_timezone
    today = local_date(now, zone)
    clock = _local_clock(now, zone)
    changed = 0
    for row in db.scalars(select(AttendanceSession).where(AttendanceSession.status == "open", AttendanceSession.activation_mode == "timetable")).all():
        if as_utc(row.ends_at) <= now:
            _close_row(db, row, None, "attendance_session.auto_closed")
            changed += 1
    system = SimpleNamespace(id=None)
    entries = db.scalars(
        select(TimetableEntry).where(
            TimetableEntry.is_active.is_(True),
            TimetableEntry.day_of_week == today.weekday(),
            TimetableEntry.start_time <= clock,
            TimetableEntry.end_time > clock,
        )
    ).all()
    for entry in entries:
        if (entry.valid_from and today < entry.valid_from) or (entry.valid_until and today > entry.valid_until):
            continue
        taken = db.scalar(select(AttendanceSession.id).where(AttendanceSession.timetable_entry_id == entry.id, AttendanceSession.session_date == today))
        if taken is not None:
            continue
        try:
            room_id = room_id_for_class(db, entry.school_class_id, entry.classroom_id)
            if room_id is None:
                continue
            _ensure_no_other_open(db, room_id, entry.school_class_id, None)
            _insert(
                db,
                course_id=entry.course_id,
                school_class_id=entry.school_class_id,
                teacher_user_id=entry.teacher_user_id,
                classroom_id=room_id,
                timetable_entry_id=entry.id,
                session_date=today,
                starts_at=combine_local(today, entry.start_time, zone),
                ends_at=combine_local(today, entry.end_time, zone),
                actor=system,
                activation_mode="timetable",
                manual_reason=None,
                action="attendance_session.auto_opened",
            )
            changed += 1
        except AppError:
            db.rollback()
    if changed:
        db.commit()
    return changed


def cancel_session(db: Session, actor: User, session_id: int, reason: str) -> AttendanceSession:
    row = db.get(AttendanceSession, session_id)
    if row is None:
        raise AppError("Attendance session not found", 404)
    require_session_manager(db, actor, row.course_id, row.school_class_id)
    if row.status not in {"scheduled", "open"}:
        raise AppError("This session cannot be cancelled", 409)
    cleaned = reason.strip()
    if len(cleaned) < 8:
        raise AppError("A reason of at least 8 characters is required", 422)
    now = utcnow()
    row.status = "cancelled"
    row.closed_at = now
    row.closed_by_user_id = actor.id
    row.updated_at = now
    if row.manual_reason:
        row.manual_reason = f"{row.manual_reason} | cancelled: {cleaned}"[:500]
    else:
        row.manual_reason = cleaned
    write_audit(db, actor.id, "attendance_session.cancelled", "attendance_session", row.id, {"reason": cleaned})
    db.commit()
    db.refresh(row)
    return row


def get_session(db: Session, user: User, session_id: int) -> AttendanceSession:
    row = db.get(AttendanceSession, session_id)
    if row is None:
        raise AppError("Attendance session not found", 404)
    _require_visible(db, user, row)
    return row


def list_sessions(db: Session, user: User, status: str | None, on_date: date | None, school_class_id: int | None, course_id: int | None):
    sync_timetable_sessions(db)
    stmt = select(AttendanceSession)
    allowed = visible_class_ids(db, user)
    if allowed is not None:
        if not allowed:
            stmt = stmt.where(AttendanceSession.teacher_user_id == user.id)
        else:
            stmt = stmt.where(or_(AttendanceSession.school_class_id.in_(allowed), AttendanceSession.teacher_user_id == user.id))
    if status:
        stmt = stmt.where(AttendanceSession.status == status)
    if on_date is not None:
        stmt = stmt.where(AttendanceSession.session_date == on_date)
    if school_class_id is not None:
        stmt = stmt.where(AttendanceSession.school_class_id == school_class_id)
    if course_id is not None:
        stmt = stmt.where(AttendanceSession.course_id == course_id)
    return db.scalars(stmt.order_by(AttendanceSession.session_date.desc(), AttendanceSession.starts_at.desc())).all()


def session_activity(db: Session, user: User, session_id: int) -> dict:
    row = get_session(db, user, session_id)
    records = db.scalars(
        select(AttendanceRecord).where(AttendanceRecord.attendance_session_id == row.id).order_by(AttendanceRecord.id)
    ).all()
    checks = db.scalars(
        select(VerificationSession)
        .where(VerificationSession.attendance_session_id == row.id)
        .order_by(VerificationSession.created_at.desc())
    ).all()
    return {"session": row, "records": records, "checks": checks, "roster": roster_status(db, row, records, checks)}


def roster_status(db: Session, row: AttendanceSession, records, checks) -> dict:
    """Who should be in this lesson and has not been marked yet.

    The roster is the students with an active class assignment and an active enrollment in the lesson's
    class and course. A student counts as marked when this session has a record that is not 'absent'.
    """
    roster = db.scalars(
        select(Student)
        .join(StudentClassAssignment, StudentClassAssignment.student_id == Student.id)
        .join(
            Enrollment,
            (Enrollment.student_id == Student.id)
            & (Enrollment.course_id == row.course_id)
            & (Enrollment.school_class_id == row.school_class_id)
            & Enrollment.is_active.is_(True),
        )
        .where(
            StudentClassAssignment.school_class_id == row.school_class_id,
            StudentClassAssignment.is_active.is_(True),
            Student.is_active.is_(True),
        )
        .order_by(Student.student_number)
    ).unique().all()
    marked = {record.student_id for record in records if record.status != "absent"}
    ids = [student.id for student in roster]
    carded = set(db.scalars(select(RFIDCard.student_id).where(RFIDCard.student_id.in_(ids), RFIDCard.is_active.is_(True))).all()) if ids else set()
    faced = set(db.scalars(select(FaceTemplate.student_id).where(FaceTemplate.student_id.in_(ids), FaceTemplate.is_active.is_(True))).all()) if ids else set()
    tries: dict[int, list] = {}
    for check in checks:  # newest first
        tries.setdefault(check.student_id, []).append(check)
    missing = []
    for student in roster:
        if student.id in marked:
            continue
        attempts = tries.get(student.id, [])
        missing.append(
            {
                "student_id": student.id,
                "student_number": student.student_number,
                "student_name": f"{student.first_name} {student.last_name}",
                "has_card": student.id in carded,
                "has_face": student.id in faced,
                "attempts": len(attempts),
                "last_result_code": attempts[0].result_code if attempts else None,
            }
        )
    return {"expected": len(roster), "marked": len([s for s in roster if s.id in marked]), "not_marked": missing}


def teaching_board(db: Session, user: User) -> dict:
    sync_timetable_sessions(db)
    runtime = get_runtime(db)
    zone = runtime.school_timezone
    today = local_date(utcnow(), zone)
    weekday = today.weekday()
    class_ids = visible_class_ids(db, user)
    entry_stmt = select(TimetableEntry).where(TimetableEntry.is_active.is_(True))
    if user.role != "administrator":
        if class_ids:
            entry_stmt = entry_stmt.where(
                or_(TimetableEntry.teacher_user_id == user.id, TimetableEntry.school_class_id.in_(class_ids))
            )
        else:
            entry_stmt = entry_stmt.where(TimetableEntry.teacher_user_id == user.id)
    entries = db.scalars(entry_stmt.order_by(TimetableEntry.day_of_week, TimetableEntry.start_time)).all()
    week = []
    monday = today - timedelta(days=weekday)
    for offset in range(7):
        day = monday + timedelta(days=offset)
        day_entries = [entry for entry in entries if entry.day_of_week == day.weekday() and _entry_covers(entry, day)]
        week.append({"date": day, "weekday": day.weekday(), "entries": day_entries})
    open_rows = list_sessions(db, user, "open", None, None, None)
    return {
        "timezone": zone,
        "school_today": today,
        "weekday": weekday,
        "entries": entries,
        "week": week,
        "open_sessions": open_rows,
    }


def _room_devices(db: Session, classroom_id: int) -> list[dict]:
    rows = db.scalars(
        select(DeviceNode)
        .where(DeviceNode.classroom_id == classroom_id, DeviceNode.is_active.is_(True))
        .order_by(DeviceNode.device_id)
    ).all()
    return [{"id": row.id, "device_id": row.device_id, "name": row.name} for row in rows]


def pack_session(db: Session, row: AttendanceSession) -> dict:
    runtime = get_runtime(db)
    zone = runtime.school_timezone
    course = db.get(Course, row.course_id)
    school_class = db.get(SchoolClass, row.school_class_id)
    room = db.get(Classroom, row.classroom_id)
    program = resolve_session_program(db, course, school_class)
    teacher = db.get(User, row.teacher_user_id) if row.teacher_user_id else None
    present = db.scalar(
        select(func.count()).select_from(AttendanceRecord).where(AttendanceRecord.attendance_session_id == row.id)
    ) or 0
    return {
        "id": row.id,
        "course_id": row.course_id,
        "course_code": course.code if course else "",
        "course_name": course.name if course else "",
        "school_class_id": row.school_class_id,
        "school_class_code": school_class.code if school_class else "",
        "school_class_name": school_class.name if school_class else "",
        "teacher_user_id": row.teacher_user_id,
        "teacher_name": teacher.full_name if teacher else None,
        "classroom_id": row.classroom_id,
        "classroom_code": room.code if room else "",
        "classroom_name": room.name if room else "",
        "program_id": program.program_id,
        "program_name": program.program_name,
        "program_note": program.program_note,
        "room_devices": _room_devices(db, row.classroom_id),
        "timetable_entry_id": row.timetable_entry_id,
        "session_date": row.session_date,
        "starts_at": row.starts_at,
        "ends_at": row.ends_at,
        "starts_at_local": format_local(row.starts_at, zone),
        "ends_at_local": format_local(row.ends_at, zone),
        "timezone": zone,
        "status": row.status,
        "opened_at": row.opened_at,
        "closed_at": row.closed_at,
        "activation_mode": row.activation_mode,
        "manual_reason": row.manual_reason,
        "present_count": int(present),
    }


def pack_check(db: Session, row: VerificationSession, zone: str) -> dict:
    student = db.get(Student, row.student_id)
    return {
        "session_id": row.id,
        "student_id": row.student_id,
        "student_number": student.student_number if student else None,
        "student_name": f"{student.first_name} {student.last_name}" if student else None,
        "status": row.status,
        "result_code": row.result_code,
        "result_message": row.result_message,
        "rfid_scanned_at": row.rfid_scanned_at or row.created_at,
        "rfid_scanned_at_local": format_local(row.rfid_scanned_at or row.created_at, zone),
        "face_similarity": row.face_similarity,
        "attendance_created": row.attendance_created,
    }


def _insert(db: Session, **kwargs) -> AttendanceSession:
    actor = kwargs.pop("actor")
    action = kwargs.pop("action")
    now = utcnow()
    row = AttendanceSession(
        status="open",
        opened_at=now,
        opened_by_user_id=actor.id,
        created_at=now,
        updated_at=now,
        **kwargs,
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError as exc:
        raise AppError("Another attendance session is already open for this room or class", 409) from exc
    write_audit(
        db,
        actor.id,
        action,
        "attendance_session",
        row.id,
        {
            "course_id": row.course_id,
            "school_class_id": row.school_class_id,
            "classroom_id": row.classroom_id,
            "activation_mode": row.activation_mode,
            "session_date": row.session_date.isoformat(),
            "manual_reason": row.manual_reason,
            "reason": row.manual_reason,
        },
    )
    db.commit()
    db.refresh(row)
    return row


def _mark_open(db: Session, row: AttendanceSession, actor: User, action: str) -> None:
    now = utcnow()
    row.status = "open"
    row.opened_at = now
    row.opened_by_user_id = actor.id
    row.updated_at = now
    write_audit(db, actor.id, action, "attendance_session", row.id, {"course_id": row.course_id, "school_class_id": row.school_class_id})


def _align_session_room(db: Session, row: AttendanceSession) -> None:
    """An already stored session follows the class room when that class has one."""
    school_class = db.get(SchoolClass, row.school_class_id)
    if school_class is None or school_class.classroom_id is None or row.classroom_id == school_class.classroom_id:
        return
    _ensure_no_other_open(db, school_class.classroom_id, row.school_class_id, row.id)
    row.classroom_id = school_class.classroom_id
    row.updated_at = utcnow()


def _ensure_no_other_open(db: Session, classroom_id: int, school_class_id: int, ignore_id: int | None) -> None:
    room_open = db.scalar(
        select(AttendanceSession).where(AttendanceSession.classroom_id == classroom_id, AttendanceSession.status == "open")
    )
    if room_open is not None and room_open.id != ignore_id:
        raise AppError("Another attendance session is already open in this room", 409)
    class_open = db.scalar(
        select(AttendanceSession).where(AttendanceSession.school_class_id == school_class_id, AttendanceSession.status == "open")
    )
    if class_open is not None and class_open.id != ignore_id:
        raise AppError("This class already has an open attendance session", 409)


def _require_visible(db: Session, user: User, row: AttendanceSession) -> None:
    allowed = visible_class_ids(db, user)
    if allowed is None:
        return
    if row.teacher_user_id == user.id or row.school_class_id in allowed:
        return
    raise AppError("Attendance session not found", 404)


def _entry_covers(entry: TimetableEntry, day: date) -> bool:
    if entry.valid_from and day < entry.valid_from:
        return False
    if entry.valid_until and day > entry.valid_until:
        return False
    return True


def _local_clock(moment: datetime, zone: str) -> time:
    from app.core.timeutil import to_zone

    local = to_zone(moment, zone)
    return time(local.hour, local.minute, local.second)


def _add_minutes(clock: time, minutes: int) -> time:
    """Add minutes without wrapping past midnight: a session opened at 23:30 ends at 23:59:59, not at 00:15."""
    start = datetime(2000, 1, 1, clock.hour, clock.minute, clock.second)
    base = start + timedelta(minutes=minutes)
    if base.date() != start.date():
        return time(23, 59, 59)
    return time(base.hour, base.minute, base.second)
