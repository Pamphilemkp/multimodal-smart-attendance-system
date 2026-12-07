"""Classes, courses, enrollments, teacher assignments, and weekly timetables."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.codes import optional_short_code, require_short_code
from app.core.errors import AppError
from app.core.timeutil import utcnow, weekday_name
from app.models import (
    AttendanceSession,
    Classroom,
    Course,
    Department,
    DeviceNode,
    Enrollment,
    Program,
    SchoolClass,
    Semester,
    Student,
    StudentClassAssignment,
    TeacherClassAssignment,
    TeacherCourseAssignment,
    TimetableEntry,
    User,
)

STUDENT_PROGRAM_NOTE = "Program taken from the enrolled student because this course and class have no program."
from app.services.audit import write_audit
from app.services.listing import paginate
from app.services.structure import require_active


def _code(value: str) -> str:
    return require_short_code(value)


def _reject_same_name(db: Session, model, name: str, message: str, exclude_id: int | None = None, **filters) -> None:
    cleaned = (name or "").strip()
    if not cleaned:
        return
    stmt = select(model)
    for key, value in filters.items():
        stmt = stmt.where(getattr(model, key) == value)
    folded = cleaned.casefold()
    for row in db.scalars(stmt).all():
        if exclude_id is not None and row.id == exclude_id:
            continue
        if (row.name or "").strip().casefold() == folded:
            raise AppError(message, 409)


def ensure_room(db: Session, name: str) -> Classroom:
    """Reuse a place row with this name, or create one. The user never sees it as its own record."""
    cleaned = name.strip()
    if not cleaned:
        raise AppError("Add a room name on this class", 422)
    existing = db.scalar(select(Classroom).where(Classroom.name == cleaned).order_by(Classroom.id))
    if existing is not None:
        if not existing.is_active:
            existing.is_active = True
            existing.updated_at = utcnow()
        return existing
    room = Classroom(
        name=cleaned,
        code=None,
        location=None,
        building_id=None,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(room)
    db.flush()
    return room


def _set_class_room(db: Session, row: SchoolClass, room_name: str | None) -> None:
    previous = row.classroom_id
    if room_name is None or not str(room_name).strip():
        row.classroom_id = None
        return
    room = ensure_room(db, room_name)
    if row.id is not None and previous != room.id:
        other_open = db.scalar(
            select(AttendanceSession.id).where(
                AttendanceSession.classroom_id == room.id,
                AttendanceSession.status == "open",
                AttendanceSession.school_class_id != row.id,
            )
        )
        if other_open is not None:
            raise AppError("Another attendance session is already open in that room", 409)
        now = utcnow()
        for entry in db.scalars(select(TimetableEntry).where(TimetableEntry.school_class_id == row.id)).all():
            entry.classroom_id = room.id
            entry.updated_at = now
        for session in db.scalars(
            select(AttendanceSession).where(
                AttendanceSession.school_class_id == row.id,
                AttendanceSession.status == "open",
            )
        ).all():
            session.classroom_id = room.id
            session.updated_at = now
    row.classroom_id = room.id
    if previous is None or previous == room.id or row.id is None:
        return
    still_used = db.scalar(
        select(SchoolClass.id).where(
            SchoolClass.classroom_id == previous,
            SchoolClass.id != row.id,
        )
    )
    if still_used is not None:
        return
    for device in db.scalars(select(DeviceNode).where(DeviceNode.classroom_id == previous)).all():
        device.classroom_id = room.id
        device.updated_at = utcnow()


def ensure_class_room(db: Session, school_class_id: int) -> int:
    """The room stored on the class. A class with no room yet gets one named from its code."""
    row = db.get(SchoolClass, school_class_id)
    if row is None or not row.is_active:
        raise AppError("Class not found", 404)
    if row.classroom_id is None:
        room = ensure_room(db, row.code)
        row.classroom_id = room.id
        row.updated_at = utcnow()
    return row.classroom_id


def _assign_device_to_class(db: Session, row: SchoolClass, device_pk: int) -> None:
    """Point this device at the class room. The room is created from the class code when needed."""
    if row.classroom_id is None:
        room = ensure_room(db, row.code)
        row.classroom_id = room.id
    device = db.get(DeviceNode, device_pk)
    if device is None:
        raise AppError("Device not found", 404)
    device.classroom_id = row.classroom_id
    device.updated_at = utcnow()


def create_school_class(
    db: Session,
    name: str,
    code: str,
    actor_id: int,
    program_id: int | None = None,
    room_name: str | None = None,
    device_id: int | None = None,
) -> SchoolClass:
    if program_id is not None:
        require_active(db, Program, program_id, "Program")
    _reject_same_name(db, SchoolClass, name, "A class with this name already exists")
    room = ensure_room(db, room_name) if room_name else None
    row = SchoolClass(
        name=name.strip(),
        code=_code(code),
        program_id=program_id,
        classroom_id=room.id if room is not None else None,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Class code already exists", 409) from exc
    if device_id is not None:
        _assign_device_to_class(db, row, device_id)
    write_audit(
        db,
        actor_id,
        "school_class.created",
        "school_class",
        row.id,
        {"code": row.code, "room_name": room.name if room is not None else None},
    )
    db.commit()
    db.refresh(row)
    return row


def update_school_class(db: Session, class_id: int, changes: dict, actor_id: int) -> SchoolClass:
    row = db.get(SchoolClass, class_id)
    if row is None:
        raise AppError("Class not found", 404)
    supplied_room = "room_name" in changes
    room_name = changes.pop("room_name", None)
    supplied_device = "device_id" in changes
    device_id = changes.pop("device_id", None)
    if "code" in changes:
        if not changes["code"]:
            raise AppError("Class code is required", 422)
        changes["code"] = _code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
        _reject_same_name(db, SchoolClass, changes["name"], "A class with this name already exists", exclude_id=row.id)
    if "program_id" in changes and changes["program_id"] is not None:
        require_active(db, Program, changes["program_id"], "Program")
    for key, value in changes.items():
        setattr(row, key, value)
    if supplied_room:
        _set_class_room(db, row, room_name)
    if supplied_device and device_id is not None:
        _assign_device_to_class(db, row, device_id)
    row.updated_at = utcnow()
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Class code already exists", 409) from exc
    details = {"fields": ",".join(sorted(changes))}
    if supplied_room:
        details["room_name"] = room_name
    write_audit(db, actor_id, "school_class.updated", "school_class", row.id, details)
    db.commit()
    db.refresh(row)
    return row


def deactivate_school_class(db: Session, class_id: int, actor_id: int) -> SchoolClass:
    row = db.get(SchoolClass, class_id)
    if row is None:
        raise AppError("Class not found", 404)
    row.is_active = False
    row.updated_at = utcnow()
    write_audit(db, actor_id, "school_class.deactivated", "school_class", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def pack_school_classes(db: Session, rows: list[SchoolClass]) -> list[dict]:
    """Ids and the room name the class edit form selects."""
    room_ids = {row.classroom_id for row in rows if row.classroom_id is not None}
    rooms: dict[int, Classroom] = {}
    device_ids: dict[int, int] = {}
    if room_ids:
        rooms = {room.id: room for room in db.scalars(select(Classroom).where(Classroom.id.in_(room_ids))).all()}
        for device in db.scalars(select(DeviceNode).where(DeviceNode.classroom_id.in_(room_ids)).order_by(DeviceNode.id)).all():
            device_ids.setdefault(device.classroom_id, device.id)
    packed = []
    for row in rows:
        room = rooms.get(row.classroom_id) if row.classroom_id is not None else None
        packed.append(
            {
                "id": row.id,
                "program_id": row.program_id,
                "classroom_id": row.classroom_id,
                "room_name": room.name if room is not None else None,
                "device_id": device_ids.get(row.classroom_id) if row.classroom_id is not None else None,
                "name": row.name,
                "code": row.code,
                "is_active": row.is_active,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            }
        )
    return packed


def list_school_classes(db: Session, q: str | None, is_active: bool | None, page: int, page_size: int):
    stmt = select(SchoolClass)
    if is_active is not None:
        stmt = stmt.where(SchoolClass.is_active.is_(is_active))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(SchoolClass.code.ilike(like), SchoolClass.name.ilike(like)))
    stmt = stmt.order_by(SchoolClass.code)
    return paginate(db, stmt, page, page_size)


def create_course(
    db: Session,
    code: str | None,
    name: str,
    description: str | None,
    actor_id: int,
    department_id: int | None = None,
    program_id: int | None = None,
    semester_id: int | None = None,
) -> Course:
    _course_links(db, department_id, program_id, semester_id)
    _reject_same_name(db, Course, name, "A course with this name already exists")
    row = Course(
        code=optional_short_code(code),
        name=name.strip(),
        description=(description or "").strip() or None,
        department_id=department_id,
        program_id=program_id,
        semester_id=semester_id,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Course code already exists", 409) from exc
    write_audit(db, actor_id, "course.created", "course", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def update_course(db: Session, course_id: int, changes: dict, actor_id: int) -> Course:
    row = db.get(Course, course_id)
    if row is None:
        raise AppError("Course not found", 404)
    if "code" in changes:
        changes["code"] = optional_short_code(changes["code"])
    if "name" in changes and changes["name"]:
        changes["name"] = changes["name"].strip()
        _reject_same_name(db, Course, changes["name"], "A course with this name already exists", exclude_id=row.id)
    if "description" in changes:
        changes["description"] = (changes["description"] or "").strip() or None
    department_id = changes["department_id"] if "department_id" in changes else row.department_id
    program_id = changes["program_id"] if "program_id" in changes else row.program_id
    semester_id = changes["semester_id"] if "semester_id" in changes else row.semester_id
    if any(key in changes for key in ("department_id", "program_id", "semester_id")):
        _course_links(db, department_id, program_id, semester_id)
    for key, value in changes.items():
        setattr(row, key, value)
    row.updated_at = utcnow()
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Course code already exists", 409) from exc
    write_audit(db, actor_id, "course.updated", "course", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_course(db: Session, course_id: int, actor_id: int) -> Course:
    row = db.get(Course, course_id)
    if row is None:
        raise AppError("Course not found", 404)
    row.is_active = False
    row.updated_at = utcnow()
    write_audit(db, actor_id, "course.deactivated", "course", row.id, {"code": row.code})
    db.commit()
    db.refresh(row)
    return row


def list_courses(db: Session, q: str | None, is_active: bool | None, page: int, page_size: int):
    stmt = select(Course)
    if is_active is not None:
        stmt = stmt.where(Course.is_active.is_(is_active))
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(Course.code.ilike(like), Course.name.ilike(like)))
    stmt = stmt.order_by(Course.name, Course.code)
    return paginate(db, stmt, page, page_size)


def assign_student_class(db: Session, school_class_id: int, student_id: int, actor_id: int) -> StudentClassAssignment:
    school_class = _active_class(db, school_class_id)
    student = db.get(Student, student_id)
    if student is None or not student.is_active:
        raise AppError("Student not found", 404)
    current = db.scalars(
        select(StudentClassAssignment).where(
            StudentClassAssignment.student_id == student_id,
            StudentClassAssignment.is_active.is_(True),
        )
    ).all()
    for row in current:
        if row.school_class_id == school_class.id:
            return row
        row.is_active = False
        row.ended_at = utcnow()
    assignment = StudentClassAssignment(
        student_id=student_id,
        school_class_id=school_class.id,
        is_active=True,
        assigned_at=utcnow(),
    )
    try:
        with db.begin_nested():
            db.add(assignment)
            db.flush()
    except IntegrityError:
        winner = db.scalar(
            select(StudentClassAssignment).where(
                StudentClassAssignment.student_id == student_id,
                StudentClassAssignment.school_class_id == school_class.id,
                StudentClassAssignment.is_active.is_(True),
            )
        )
        if winner is None:
            raise AppError("Could not assign the student to this class", 409)
        db.commit()
        return winner
    write_audit(
        db,
        actor_id,
        "student_class.assigned",
        "student_class_assignment",
        assignment.id,
        {"student_id": student_id, "school_class_id": school_class.id},
    )
    db.commit()
    db.refresh(assignment)
    return assignment


def update_student_class(db: Session, assignment_id: int, changes: dict, actor_id: int) -> StudentClassAssignment:
    row = db.get(StudentClassAssignment, assignment_id)
    if row is None:
        raise AppError("Class assignment not found", 404)
    student_id = changes.get("student_id", row.student_id)
    school_class_id = changes.get("school_class_id", row.school_class_id)
    active = changes.get("is_active", row.is_active)
    if active:
        _active_class(db, school_class_id)
        student = db.get(Student, student_id)
        if student is None or not student.is_active:
            raise AppError("Student not found", 404)
        existing = db.scalar(
            select(StudentClassAssignment).where(
                StudentClassAssignment.student_id == student_id,
                StudentClassAssignment.school_class_id == school_class_id,
                StudentClassAssignment.is_active.is_(True),
                StudentClassAssignment.id != row.id,
            )
        )
        if existing is not None:
            raise AppError("That student is already in this class", 409)
    for key, value in changes.items():
        setattr(row, key, value)
    if "is_active" in changes:
        row.ended_at = None if changes["is_active"] else utcnow()
    write_audit(db, actor_id, "student_class.updated", "student_class_assignment", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def end_student_class(db: Session, assignment_id: int, actor_id: int) -> StudentClassAssignment:
    row = db.get(StudentClassAssignment, assignment_id)
    if row is None:
        raise AppError("Class assignment not found", 404)
    row.is_active = False
    row.ended_at = utcnow()
    write_audit(db, actor_id, "student_class.ended", "student_class_assignment", row.id, {"student_id": row.student_id})
    db.commit()
    db.refresh(row)
    return row


def list_student_classes(db: Session, school_class_id: int | None, student_id: int | None, active_only: bool):
    stmt = select(StudentClassAssignment)
    if school_class_id is not None:
        stmt = stmt.where(StudentClassAssignment.school_class_id == school_class_id)
    if student_id is not None:
        stmt = stmt.where(StudentClassAssignment.student_id == student_id)
    if active_only:
        stmt = stmt.where(StudentClassAssignment.is_active.is_(True))
    return db.scalars(stmt.order_by(StudentClassAssignment.assigned_at.desc())).all()


def enroll_student(db: Session, course_id: int, school_class_id: int, student_id: int, actor_id: int) -> Enrollment:
    course = _active_course(db, course_id)
    school_class = _active_class(db, school_class_id)
    student = db.get(Student, student_id)
    if student is None or not student.is_active:
        raise AppError("Student not found", 404)
    membership = db.scalar(
        select(StudentClassAssignment).where(
            StudentClassAssignment.student_id == student_id,
            StudentClassAssignment.school_class_id == school_class.id,
            StudentClassAssignment.is_active.is_(True),
        )
    )
    if membership is None:
        raise AppError("Assign the student to this class before enrolling them in the course", 409)
    existing = db.scalar(
        select(Enrollment).where(
            Enrollment.student_id == student_id,
            Enrollment.course_id == course.id,
            Enrollment.is_active.is_(True),
        )
    )
    if existing is not None:
        if existing.school_class_id == school_class.id:
            return existing
        other = db.get(SchoolClass, existing.school_class_id)
        raise AppError(
            f"The student is already enrolled in this course in class {other.code if other else existing.school_class_id}. "
            "Use Transfer to move the student to another class.",
            409,
        )
    row = Enrollment(
        student_id=student_id,
        course_id=course.id,
        school_class_id=school_class.id,
        is_active=True,
        enrolled_at=utcnow(),
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        # A concurrent request created the same enrollment first. Return that row.
        winner = db.scalar(
            select(Enrollment).where(
                Enrollment.student_id == student_id,
                Enrollment.course_id == course.id,
                Enrollment.is_active.is_(True),
            )
        )
        if winner is not None and winner.school_class_id == school_class.id:
            return winner
        raise AppError("The student is already enrolled in this course", 409)
    write_audit(
        db,
        actor_id,
        "enrollment.created",
        "enrollment",
        row.id,
        {"student_id": student_id, "course_id": course.id, "school_class_id": school_class.id},
    )
    db.commit()
    db.refresh(row)
    return row


def transfer_enrollment(db: Session, enrollment_id: int, school_class_id: int, actor_id: int) -> Enrollment:
    """Move one student's course enrollment to another class in a single transaction.

    The old enrollment is ended, not deleted, so attendance already recorded for the
    old class stays traceable. The student's class membership moves with it.
    """
    old = db.get(Enrollment, enrollment_id)
    if old is None:
        raise AppError("Enrollment not found", 404)
    if not old.is_active:
        raise AppError("Only an active enrollment can be transferred", 409)
    if old.school_class_id == school_class_id:
        raise AppError("The student is already in that class", 409)
    target = _active_class(db, school_class_id)
    course = _active_course(db, old.course_id)
    student = db.get(Student, old.student_id)
    if student is None or not student.is_active:
        raise AppError("Student not found", 404)
    from_class_id = old.school_class_id
    old.is_active = False
    old.ended_at = utcnow()
    db.flush()
    # Membership moves to the new class (the previous membership is ended by assign_student_class).
    memberships = db.scalars(
        select(StudentClassAssignment).where(
            StudentClassAssignment.student_id == student.id,
            StudentClassAssignment.is_active.is_(True),
        )
    ).all()
    for membership in memberships:
        if membership.school_class_id != target.id:
            membership.is_active = False
            membership.ended_at = utcnow()
    db.flush()
    if not any(item.school_class_id == target.id for item in memberships):
        db.add(StudentClassAssignment(student_id=student.id, school_class_id=target.id, is_active=True, assigned_at=utcnow()))
    new = Enrollment(student_id=student.id, course_id=course.id, school_class_id=target.id, is_active=True, enrolled_at=utcnow())
    try:
        with db.begin_nested():
            db.add(new)
            db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("The student is already enrolled in this course", 409) from exc
    write_audit(
        db,
        actor_id,
        "enrollment.transferred",
        "enrollment",
        new.id,
        {
            "student_id": student.id,
            "course_id": course.id,
            "from_school_class_id": from_class_id,
            "to_school_class_id": target.id,
            "previous_enrollment_id": old.id,
        },
    )
    db.commit()
    db.refresh(new)
    return new


def update_enrollment(db: Session, enrollment_id: int, changes: dict, actor_id: int) -> Enrollment:
    row = db.get(Enrollment, enrollment_id)
    if row is None:
        raise AppError("Enrollment not found", 404)
    student_id = changes.get("student_id", row.student_id)
    course_id = changes.get("course_id", row.course_id)
    school_class_id = changes.get("school_class_id", row.school_class_id)
    active = changes.get("is_active", row.is_active)
    if (
        row.is_active
        and active
        and school_class_id != row.school_class_id
        and student_id == row.student_id
        and course_id == row.course_id
    ):
        # Moving a live enrollment to another class is a transfer. The old row is kept as history.
        return transfer_enrollment(db, row.id, school_class_id, actor_id)
    if active:
        _active_course(db, course_id)
        _active_class(db, school_class_id)
        student = db.get(Student, student_id)
        if student is None or not student.is_active:
            raise AppError("Student not found", 404)
        membership = db.scalar(
            select(StudentClassAssignment).where(
                StudentClassAssignment.student_id == student_id,
                StudentClassAssignment.school_class_id == school_class_id,
                StudentClassAssignment.is_active.is_(True),
            )
        )
        if membership is None:
            raise AppError("Assign the student to this class before enrolling them in the course", 409)
        existing = db.scalar(
            select(Enrollment).where(
                Enrollment.student_id == student_id,
                Enrollment.course_id == course_id,
                Enrollment.is_active.is_(True),
                Enrollment.id != row.id,
            )
        )
        if existing is not None:
            raise AppError("That student is already enrolled in this course. Use Transfer to change class.", 409)
    for key, value in changes.items():
        setattr(row, key, value)
    if "is_active" in changes:
        row.ended_at = None if changes["is_active"] else utcnow()
    write_audit(db, actor_id, "enrollment.updated", "enrollment", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def end_enrollment(db: Session, enrollment_id: int, actor_id: int) -> Enrollment:
    row = db.get(Enrollment, enrollment_id)
    if row is None:
        raise AppError("Enrollment not found", 404)
    row.is_active = False
    row.ended_at = utcnow()
    write_audit(db, actor_id, "enrollment.ended", "enrollment", row.id, {"student_id": row.student_id, "course_id": row.course_id})
    db.commit()
    db.refresh(row)
    return row


def list_enrollments(db: Session, course_id: int | None, school_class_id: int | None, student_id: int | None, active_only: bool):
    stmt = select(Enrollment)
    if course_id is not None:
        stmt = stmt.where(Enrollment.course_id == course_id)
    if school_class_id is not None:
        stmt = stmt.where(Enrollment.school_class_id == school_class_id)
    if student_id is not None:
        stmt = stmt.where(Enrollment.student_id == student_id)
    if active_only:
        stmt = stmt.where(Enrollment.is_active.is_(True))
    return db.scalars(stmt.order_by(Enrollment.enrolled_at.desc())).all()


def assign_teacher_class(db: Session, user_id: int, school_class_id: int, actor_id: int) -> TeacherClassAssignment:
    _teacher(db, user_id)
    _active_class(db, school_class_id)
    existing = db.scalar(
        select(TeacherClassAssignment).where(
            TeacherClassAssignment.user_id == user_id,
            TeacherClassAssignment.school_class_id == school_class_id,
            TeacherClassAssignment.is_active.is_(True),
        )
    )
    if existing is not None:
        return existing
    row = TeacherClassAssignment(user_id=user_id, school_class_id=school_class_id, is_active=True, assigned_at=utcnow())
    db.add(row)
    db.flush()
    write_audit(db, actor_id, "teacher_class.assigned", "teacher_class_assignment", row.id, {"user_id": user_id, "school_class_id": school_class_id})
    db.commit()
    db.refresh(row)
    return row


def update_teacher_class(db: Session, assignment_id: int, changes: dict, actor_id: int) -> TeacherClassAssignment:
    row = db.get(TeacherClassAssignment, assignment_id)
    if row is None:
        raise AppError("Teacher class assignment not found", 404)
    user_id = changes.get("user_id", row.user_id)
    school_class_id = changes.get("school_class_id", row.school_class_id)
    active = changes.get("is_active", row.is_active)
    if active:
        _teacher(db, user_id)
        _active_class(db, school_class_id)
        existing = db.scalar(
            select(TeacherClassAssignment).where(
                TeacherClassAssignment.user_id == user_id,
                TeacherClassAssignment.school_class_id == school_class_id,
                TeacherClassAssignment.is_active.is_(True),
                TeacherClassAssignment.id != row.id,
            )
        )
        if existing is not None:
            raise AppError("That lecturer is already assigned to this class", 409)
    elif "user_id" in changes:
        _teacher(db, user_id)
    for key, value in changes.items():
        setattr(row, key, value)
    if "is_active" in changes:
        row.ended_at = None if changes["is_active"] else utcnow()
    write_audit(db, actor_id, "teacher_class.updated", "teacher_class_assignment", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def end_teacher_class(db: Session, assignment_id: int, actor_id: int) -> TeacherClassAssignment:
    row = db.get(TeacherClassAssignment, assignment_id)
    if row is None:
        raise AppError("Teacher class assignment not found", 404)
    row.is_active = False
    row.ended_at = utcnow()
    write_audit(db, actor_id, "teacher_class.ended", "teacher_class_assignment", row.id, {"user_id": row.user_id})
    db.commit()
    db.refresh(row)
    return row


def assign_teacher_course(db: Session, user_id: int, course_id: int, school_class_id: int, actor_id: int) -> TeacherCourseAssignment:
    _teacher(db, user_id)
    _active_course(db, course_id)
    _active_class(db, school_class_id)
    existing = db.scalar(
        select(TeacherCourseAssignment).where(
            TeacherCourseAssignment.user_id == user_id,
            TeacherCourseAssignment.course_id == course_id,
            TeacherCourseAssignment.school_class_id == school_class_id,
            TeacherCourseAssignment.is_active.is_(True),
        )
    )
    if existing is not None:
        return existing
    row = TeacherCourseAssignment(
        user_id=user_id,
        course_id=course_id,
        school_class_id=school_class_id,
        is_active=True,
        assigned_at=utcnow(),
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        actor_id,
        "teacher_course.assigned",
        "teacher_course_assignment",
        row.id,
        {"user_id": user_id, "course_id": course_id, "school_class_id": school_class_id},
    )
    db.commit()
    db.refresh(row)
    return row


def update_teacher_course(db: Session, assignment_id: int, changes: dict, actor_id: int) -> TeacherCourseAssignment:
    row = db.get(TeacherCourseAssignment, assignment_id)
    if row is None:
        raise AppError("Teacher course assignment not found", 404)
    user_id = changes.get("user_id", row.user_id)
    course_id = changes.get("course_id", row.course_id)
    school_class_id = changes.get("school_class_id", row.school_class_id)
    active = changes.get("is_active", row.is_active)
    if active:
        _teacher(db, user_id)
        _active_course(db, course_id)
        _active_class(db, school_class_id)
        existing = db.scalar(
            select(TeacherCourseAssignment).where(
                TeacherCourseAssignment.user_id == user_id,
                TeacherCourseAssignment.course_id == course_id,
                TeacherCourseAssignment.school_class_id == school_class_id,
                TeacherCourseAssignment.is_active.is_(True),
                TeacherCourseAssignment.id != row.id,
            )
        )
        if existing is not None:
            raise AppError("That lecturer is already assigned to this class and course", 409)
    elif "user_id" in changes:
        _teacher(db, user_id)
    for key, value in changes.items():
        setattr(row, key, value)
    if "is_active" in changes:
        row.ended_at = None if changes["is_active"] else utcnow()
    write_audit(db, actor_id, "teacher_course.updated", "teacher_course_assignment", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def end_teacher_course(db: Session, assignment_id: int, actor_id: int) -> TeacherCourseAssignment:
    row = db.get(TeacherCourseAssignment, assignment_id)
    if row is None:
        raise AppError("Teacher course assignment not found", 404)
    row.is_active = False
    row.ended_at = utcnow()
    write_audit(db, actor_id, "teacher_course.ended", "teacher_course_assignment", row.id, {"user_id": row.user_id})
    db.commit()
    db.refresh(row)
    return row


def list_teacher_classes(db: Session, user_id: int | None, school_class_id: int | None):
    stmt = select(TeacherClassAssignment).where(TeacherClassAssignment.is_active.is_(True))
    if user_id is not None:
        stmt = stmt.where(TeacherClassAssignment.user_id == user_id)
    if school_class_id is not None:
        stmt = stmt.where(TeacherClassAssignment.school_class_id == school_class_id)
    return db.scalars(stmt.order_by(TeacherClassAssignment.assigned_at.desc())).all()


def list_teacher_courses(db: Session, user_id: int | None, course_id: int | None, school_class_id: int | None):
    stmt = select(TeacherCourseAssignment).where(TeacherCourseAssignment.is_active.is_(True))
    if user_id is not None:
        stmt = stmt.where(TeacherCourseAssignment.user_id == user_id)
    if course_id is not None:
        stmt = stmt.where(TeacherCourseAssignment.course_id == course_id)
    if school_class_id is not None:
        stmt = stmt.where(TeacherCourseAssignment.school_class_id == school_class_id)
    return db.scalars(stmt.order_by(TeacherCourseAssignment.assigned_at.desc())).all()


def teacher_can_manage(db: Session, user: User, course_id: int, school_class_id: int) -> bool:
    if user.role == "administrator" and user.is_active:
        return True
    if user.role != "teacher" or not user.is_active:
        return False
    has_class = db.scalar(
        select(TeacherClassAssignment.id).where(
            TeacherClassAssignment.user_id == user.id,
            TeacherClassAssignment.school_class_id == school_class_id,
            TeacherClassAssignment.is_active.is_(True),
        )
    )
    has_course = db.scalar(
        select(TeacherCourseAssignment.id).where(
            TeacherCourseAssignment.user_id == user.id,
            TeacherCourseAssignment.course_id == course_id,
            TeacherCourseAssignment.school_class_id == school_class_id,
            TeacherCourseAssignment.is_active.is_(True),
        )
    )
    return has_class is not None and has_course is not None


def require_session_manager(db: Session, user: User, course_id: int, school_class_id: int) -> None:
    if not teacher_can_manage(db, user, course_id, school_class_id):
        raise AppError("You are not authorized for this class and course", 403)


@dataclass(frozen=True)
class ProgramResolution:
    program_id: int | None
    program_name: str | None
    program_note: str | None
    ambiguous: bool


def _linked_program(db: Session, program_id: int | None) -> Program | None:
    if program_id is None:
        return None
    return db.get(Program, program_id)


def resolve_session_program(
    db: Session,
    course: Course | None,
    school_class: SchoolClass | None,
    student: Student | None = None,
    enrolled: bool | None = None,
) -> ProgramResolution:
    """Pick the program for an open session. Never the first program row in the table.

    A missing program does not reject the scan. The course is used when it
    matches the class, or when the class has none. When those two differ, the
    class program is used. The student's program is used when neither record
    has one. Other programs in the database are ignored.
    """
    course_program = _linked_program(db, course.program_id if course is not None else None)
    class_program = _linked_program(db, school_class.program_id if school_class is not None else None)
    if course_program is not None and (class_program is None or class_program.id == course_program.id):
        return ProgramResolution(course_program.id, course_program.name, None, False)
    if class_program is not None:
        return ProgramResolution(class_program.id, class_program.name, None, False)
    if course_program is not None:
        return ProgramResolution(course_program.id, course_program.name, None, False)
    if student is not None:
        student_program = _linked_program(db, student.program_id)
        if student_program is not None:
            note = STUDENT_PROGRAM_NOTE if enrolled else None
            return ProgramResolution(student_program.id, student_program.name, note, False)
    return ProgramResolution(None, None, None, False)


def student_matches_session(db: Session, student_id: int, course_id: int, school_class_id: int) -> bool:
    membership = db.scalar(
        select(StudentClassAssignment.id).where(
            StudentClassAssignment.student_id == student_id,
            StudentClassAssignment.school_class_id == school_class_id,
            StudentClassAssignment.is_active.is_(True),
        )
    )
    if membership is None:
        return False
    enrollment = db.scalar(
        select(Enrollment.id).where(
            Enrollment.student_id == student_id,
            Enrollment.course_id == course_id,
            Enrollment.school_class_id == school_class_id,
            Enrollment.is_active.is_(True),
        )
    )
    return enrollment is not None


def room_id_for_class(db: Session, school_class_id: int, classroom_id: int | None) -> int:
    """The room stored on the class wins. A caller-supplied id is only a fallback."""
    school_class = db.get(SchoolClass, school_class_id)
    if school_class is None or not school_class.is_active:
        raise AppError("Class not found", 404)
    if school_class.classroom_id is not None:
        return school_class.classroom_id
    if classroom_id is not None:
        return classroom_id
    raise AppError("Add a room name on this class before scheduling it", 422)


def create_timetable(db: Session, data, actor_id: int) -> TimetableEntry:
    room_id = room_id_for_class(db, data.school_class_id, data.classroom_id)
    _validate_slot(db, data.course_id, data.school_class_id, data.teacher_user_id, room_id, data.day_of_week, data.start_time, data.end_time, data.valid_from, data.valid_until, None)
    row = TimetableEntry(
        course_id=data.course_id,
        school_class_id=data.school_class_id,
        teacher_user_id=data.teacher_user_id,
        classroom_id=room_id,
        day_of_week=data.day_of_week,
        start_time=data.start_time,
        end_time=data.end_time,
        valid_from=data.valid_from,
        valid_until=data.valid_until,
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    db.flush()
    write_audit(
        db,
        actor_id,
        "timetable.created",
        "timetable_entry",
        row.id,
        {
            "course_id": row.course_id,
            "school_class_id": row.school_class_id,
            "classroom_id": row.classroom_id,
            "teacher_user_id": row.teacher_user_id,
            "day_of_week": row.day_of_week,
        },
    )
    db.commit()
    db.refresh(row)
    return row


def update_timetable(db: Session, entry_id: int, changes: dict, actor_id: int) -> TimetableEntry:
    row = db.get(TimetableEntry, entry_id)
    if row is None:
        raise AppError("Timetable entry not found", 404)
    course_id = changes.get("course_id", row.course_id)
    school_class_id = changes.get("school_class_id", row.school_class_id)
    teacher_user_id = changes.get("teacher_user_id", row.teacher_user_id)
    school_class = db.get(SchoolClass, school_class_id)
    if school_class is not None and school_class.classroom_id is not None:
        changes["classroom_id"] = school_class.classroom_id
    elif changes.get("classroom_id") is None:
        changes.pop("classroom_id", None)
    classroom_id = changes.get("classroom_id", row.classroom_id)
    day_of_week = changes.get("day_of_week", row.day_of_week)
    start_time = changes.get("start_time", row.start_time)
    end_time = changes.get("end_time", row.end_time)
    valid_from = changes["valid_from"] if "valid_from" in changes else row.valid_from
    valid_until = changes["valid_until"] if "valid_until" in changes else row.valid_until
    if changes.get("is_active", row.is_active):
        _validate_slot(db, course_id, school_class_id, teacher_user_id, classroom_id, day_of_week, start_time, end_time, valid_from, valid_until, row.id)
    for key, value in changes.items():
        setattr(row, key, value)
    row.updated_at = utcnow()
    write_audit(db, actor_id, "timetable.updated", "timetable_entry", row.id, {"fields": ",".join(sorted(changes))})
    db.commit()
    db.refresh(row)
    return row


def deactivate_timetable(db: Session, entry_id: int, actor_id: int) -> TimetableEntry:
    row = db.get(TimetableEntry, entry_id)
    if row is None:
        raise AppError("Timetable entry not found", 404)
    row.is_active = False
    row.updated_at = utcnow()
    write_audit(db, actor_id, "timetable.deactivated", "timetable_entry", row.id, {"course_id": row.course_id})
    db.commit()
    db.refresh(row)
    return row


def list_timetable(
    db: Session,
    school_class_id: int | None,
    teacher_user_id: int | None,
    classroom_id: int | None,
    day_of_week: int | None,
    active_only: bool,
):
    stmt = select(TimetableEntry)
    if school_class_id is not None:
        stmt = stmt.where(TimetableEntry.school_class_id == school_class_id)
    if teacher_user_id is not None:
        stmt = stmt.where(TimetableEntry.teacher_user_id == teacher_user_id)
    if classroom_id is not None:
        stmt = stmt.where(TimetableEntry.classroom_id == classroom_id)
    if day_of_week is not None:
        stmt = stmt.where(TimetableEntry.day_of_week == day_of_week)
    if active_only:
        stmt = stmt.where(TimetableEntry.is_active.is_(True))
    stmt = stmt.order_by(TimetableEntry.day_of_week, TimetableEntry.start_time, TimetableEntry.id)
    return db.scalars(stmt).all()


def visible_class_ids(db: Session, user: User) -> set[int] | None:
    """None means the caller may see every class. Teachers see assigned classes."""
    if user.role == "administrator":
        return None
    rows = db.scalars(
        select(TeacherClassAssignment.school_class_id).where(
            TeacherClassAssignment.user_id == user.id,
            TeacherClassAssignment.is_active.is_(True),
        )
    ).all()
    return set(rows)


def _course_links(db: Session, department_id: int | None, program_id: int | None, semester_id: int | None) -> None:
    department = require_active(db, Department, department_id, "Department") if department_id is not None else None
    program = require_active(db, Program, program_id, "Program") if program_id is not None else None
    if semester_id is not None:
        require_active(db, Semester, semester_id, "Semester")
    if department is not None and program is not None and program.department_id != department.id:
        raise AppError("That program does not belong to the selected department", 422)


def _active_class(db: Session, class_id: int) -> SchoolClass:
    row = db.get(SchoolClass, class_id)
    if row is None or not row.is_active:
        raise AppError("Class not found", 404)
    return row


def _active_course(db: Session, course_id: int) -> Course:
    row = db.get(Course, course_id)
    if row is None or not row.is_active:
        raise AppError("Course not found", 404)
    return row


def _teacher(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.role not in {"teacher", "administrator"}:
        raise AppError("Teacher not found", 404)
    return user


def _validate_slot(
    db: Session,
    course_id: int,
    school_class_id: int,
    teacher_user_id: int,
    classroom_id: int,
    day_of_week: int,
    start_time: time,
    end_time: time,
    valid_from: date | None,
    valid_until: date | None,
    ignore_id: int | None,
) -> None:
    if day_of_week < 0 or day_of_week > 6:
        raise AppError("day_of_week must be 0 (Monday) through 6 (Sunday)", 422)
    if start_time >= end_time:
        raise AppError("The end time must be after the start time", 422)
    if valid_from and valid_until and valid_from > valid_until:
        raise AppError("valid_from must be on or before valid_until", 422)
    _active_course(db, course_id)
    _active_class(db, school_class_id)
    _teacher(db, teacher_user_id)
    room = db.get(Classroom, classroom_id)
    if room is None or not room.is_active:
        raise AppError("Room not found", 404)
    others = db.scalars(
        select(TimetableEntry).where(TimetableEntry.is_active.is_(True), TimetableEntry.day_of_week == day_of_week)
    ).all()
    for other in others:
        if ignore_id is not None and other.id == ignore_id:
            continue
        if not _times_overlap(start_time, end_time, other.start_time, other.end_time):
            continue
        if not _dates_overlap(valid_from, valid_until, other.valid_from, other.valid_until):
            continue
        if other.classroom_id == classroom_id:
            raise AppError(f"That room already has a class on {weekday_name(day_of_week)} at this time", 409)
        if other.school_class_id == school_class_id:
            raise AppError(f"That class already has a lesson on {weekday_name(day_of_week)} at this time", 409)
        if other.teacher_user_id == teacher_user_id:
            raise AppError(f"That teacher already has a lesson on {weekday_name(day_of_week)} at this time", 409)


def _times_overlap(start_a: time, end_a: time, start_b: time, end_b: time) -> bool:
    return start_a < end_b and start_b < end_a


def _dates_overlap(a_from: date | None, a_until: date | None, b_from: date | None, b_until: date | None) -> bool:
    start_a = a_from or date.min
    end_a = a_until or date.max
    start_b = b_from or date.min
    end_b = b_until or date.max
    return start_a <= end_b and start_b <= end_a
