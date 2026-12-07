"""Delete a row only when nothing that must be kept still points at it.

Attendance, verification sessions, and other history stay. A blocked delete
returns HTTP 409 and tells the administrator to deactivate the row. A free
row is removed. It is not silently deactivated.
"""

from __future__ import annotations

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.services import profile_photo
from app.core.errors import AppError
from app.models import (
    AcademicUnit,
    AcademicYear,
    AttendanceRecord,
    AttendanceSession,
    BiometricConsent,
    Building,
    Classroom,
    Course,
    Department,
    DeviceEvent,
    DeviceNode,
    Enrollment,
    FaceTemplate,
    Program,
    RFIDCard,
    RfidCardEvent,
    SchoolClass,
    Semester,
    Student,
    StudentClassAssignment,
    TeacherClassAssignment,
    TeacherCourseAssignment,
    TimetableEntry,
    User,
    VerificationSession,
)
from app.services.audit import write_audit


def _blocked(label: str) -> AppError:
    return AppError(
        f"This {label} is still used by another record or by attendance history. Deactivate it instead of deleting it.",
        409,
    )


def _hit(db: Session, statement) -> bool:
    return db.scalar(statement.limit(1)) is not None


def _guard(db: Session, label: str, *statements) -> None:
    for statement in statements:
        if _hit(db, statement):
            raise _blocked(label)


def _finish(db: Session, row, actor_id: int, action: str, entity_type: str, details: dict | None, label: str) -> None:
    entity_id = row.id
    db.delete(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise _blocked(label) from exc
    write_audit(db, actor_id, action, entity_type, entity_id, details)
    db.commit()


def remove_unit(db: Session, unit_id: int, actor_id: int) -> None:
    row = db.get(AcademicUnit, unit_id)
    if row is None:
        raise AppError("Faculty or school not found", 404)
    _guard(
        db,
        "faculty or school",
        select(Department.id).where(Department.academic_unit_id == row.id),
    )
    _finish(db, row, actor_id, "academic_unit.deleted", "academic_unit", {"name": row.name}, "faculty or school")


def remove_department(db: Session, department_id: int, actor_id: int) -> None:
    row = db.get(Department, department_id)
    if row is None:
        raise AppError("Department not found", 404)
    _guard(
        db,
        "department",
        select(Student.id).where(Student.department_id == row.id),
        select(Program.id).where(Program.department_id == row.id),
        select(Course.id).where(Course.department_id == row.id),
        select(AttendanceRecord.id)
        .join(Student, AttendanceRecord.student_id == Student.id)
        .where(Student.department_id == row.id),
        select(AttendanceRecord.id)
        .join(Course, AttendanceRecord.course_id == Course.id)
        .where(Course.department_id == row.id),
    )
    _finish(db, row, actor_id, "department.deleted", "department", {"name": row.name}, "department")


def remove_program(db: Session, program_id: int, actor_id: int) -> None:
    row = db.get(Program, program_id)
    if row is None:
        raise AppError("Program not found", 404)
    _guard(
        db,
        "program",
        select(Student.id).where(Student.program_id == row.id),
        select(SchoolClass.id).where(SchoolClass.program_id == row.id),
        select(Course.id).where(Course.program_id == row.id),
        select(AttendanceRecord.id)
        .join(Course, AttendanceRecord.course_id == Course.id)
        .where(Course.program_id == row.id),
    )
    _finish(db, row, actor_id, "program.deleted", "program", {"name": row.name}, "program")


def remove_year(db: Session, year_id: int, actor_id: int) -> None:
    row = db.get(AcademicYear, year_id)
    if row is None:
        raise AppError("Academic year not found", 404)
    _guard(db, "academic year", select(Semester.id).where(Semester.academic_year_id == row.id))
    _finish(db, row, actor_id, "academic_year.deleted", "academic_year", {"name": row.name}, "academic year")


def remove_semester(db: Session, semester_id: int, actor_id: int) -> None:
    row = db.get(Semester, semester_id)
    if row is None:
        raise AppError("Semester not found", 404)
    _guard(
        db,
        "semester",
        select(Course.id).where(Course.semester_id == row.id),
        select(AttendanceRecord.id)
        .join(Course, AttendanceRecord.course_id == Course.id)
        .where(Course.semester_id == row.id),
    )
    _finish(db, row, actor_id, "semester.deleted", "semester", {"name": row.name}, "semester")


def remove_course(db: Session, course_id: int, actor_id: int) -> None:
    row = db.get(Course, course_id)
    if row is None:
        raise AppError("Course not found", 404)
    _guard(
        db,
        "course",
        select(Enrollment.id).where(Enrollment.course_id == row.id),
        select(TeacherCourseAssignment.id).where(TeacherCourseAssignment.course_id == row.id),
        select(TimetableEntry.id).where(TimetableEntry.course_id == row.id),
        select(AttendanceSession.id).where(AttendanceSession.course_id == row.id),
        select(AttendanceRecord.id).where(AttendanceRecord.course_id == row.id),
    )
    _finish(db, row, actor_id, "course.deleted", "course", {"name": row.name}, "course")


def remove_school_class(db: Session, class_id: int, actor_id: int) -> None:
    row = db.get(SchoolClass, class_id)
    if row is None:
        raise AppError("Class not found", 404)
    _guard(
        db,
        "class",
        select(StudentClassAssignment.id).where(StudentClassAssignment.school_class_id == row.id),
        select(Enrollment.id).where(Enrollment.school_class_id == row.id),
        select(TeacherClassAssignment.id).where(TeacherClassAssignment.school_class_id == row.id),
        select(TeacherCourseAssignment.id).where(TeacherCourseAssignment.school_class_id == row.id),
        select(TimetableEntry.id).where(TimetableEntry.school_class_id == row.id),
        select(AttendanceSession.id).where(AttendanceSession.school_class_id == row.id),
        select(AttendanceRecord.id).where(AttendanceRecord.school_class_id == row.id),
    )
    _finish(db, row, actor_id, "school_class.deleted", "school_class", {"code": row.code}, "class")


def remove_building(db: Session, building_id: int, actor_id: int) -> None:
    row = db.get(Building, building_id)
    if row is None:
        raise AppError("Building not found", 404)
    _guard(db, "building", select(Classroom.id).where(Classroom.building_id == row.id))
    _finish(db, row, actor_id, "building.deleted", "building", {"name": row.name}, "building")


def remove_classroom(db: Session, classroom_id: int, actor_id: int) -> None:
    row = db.get(Classroom, classroom_id)
    if row is None:
        raise AppError("Classroom not found", 404)
    _guard(
        db,
        "room",
        select(DeviceNode.id).where(DeviceNode.classroom_id == row.id),
        select(TimetableEntry.id).where(TimetableEntry.classroom_id == row.id),
        select(AttendanceSession.id).where(AttendanceSession.classroom_id == row.id),
        select(AttendanceRecord.id).where(AttendanceRecord.classroom_id == row.id),
    )
    _finish(db, row, actor_id, "classroom.deleted", "classroom", {"name": row.name}, "room")


def _purge_student_owned_rows(db: Session, student_id: int) -> None:
    """Remove rows that belong to this student so the student row can be deleted.

    Courses, classes, rooms, and devices stay. Only this student's cards,
    face templates, consent, verification attempts, attendance, enrollments,
    class membership, and card history are removed.
    """
    card_ids = list(db.scalars(select(RFIDCard.id).where(RFIDCard.student_id == student_id)).all())
    db.execute(delete(AttendanceRecord).where(AttendanceRecord.student_id == student_id))
    db.execute(delete(VerificationSession).where(VerificationSession.student_id == student_id))
    event_match = RfidCardEvent.student_id == student_id
    if card_ids:
        event_match = or_(event_match, RfidCardEvent.card_id.in_(card_ids))
    db.execute(delete(RfidCardEvent).where(event_match))
    db.execute(delete(FaceTemplate).where(FaceTemplate.student_id == student_id))
    profile_photo.delete_photo(student_id)
    db.execute(delete(BiometricConsent).where(BiometricConsent.student_id == student_id))
    db.execute(delete(RFIDCard).where(RFIDCard.student_id == student_id))
    db.execute(delete(Enrollment).where(Enrollment.student_id == student_id))
    db.execute(delete(StudentClassAssignment).where(StudentClassAssignment.student_id == student_id))
    db.flush()


def remove_student(db: Session, student_id: int, actor_id: int) -> None:
    row = db.get(Student, student_id)
    if row is None:
        raise AppError("Student not found", 404)
    student_number = row.student_number
    _purge_student_owned_rows(db, row.id)
    _finish(
        db,
        row,
        actor_id,
        "student.deleted",
        "student",
        {"student_number": student_number},
        "student",
    )


def remove_user(db: Session, user_id: int, actor: User) -> None:
    row = db.get(User, user_id)
    if row is None:
        raise AppError("User not found", 404)
    if row.id == actor.id:
        raise AppError("You cannot delete your own account", 409)
    if row.role == "administrator" and row.is_active:
        others = db.scalars(
            select(User.id).where(User.role == "administrator", User.is_active.is_(True), User.id != row.id)
        ).first()
        if others is None:
            raise AppError("The last administrator cannot be deleted", 409)
    _guard(
        db,
        "lecturer",
        select(TeacherClassAssignment.id).where(TeacherClassAssignment.user_id == row.id),
        select(TeacherCourseAssignment.id).where(TeacherCourseAssignment.user_id == row.id),
        select(TimetableEntry.id).where(TimetableEntry.teacher_user_id == row.id),
        select(AttendanceSession.id).where(
            or_(
                AttendanceSession.teacher_user_id == row.id,
                AttendanceSession.opened_by_user_id == row.id,
                AttendanceSession.closed_by_user_id == row.id,
            )
        ),
        select(AttendanceRecord.id).where(
            or_(
                AttendanceRecord.created_by_user_id == row.id,
                AttendanceRecord.corrected_by_user_id == row.id,
            )
        ),
        select(BiometricConsent.id).where(BiometricConsent.granted_by_user_id == row.id),
    )
    _finish(db, row, actor.id, "user.deleted", "user", {"email": row.email, "role": row.role}, "lecturer")


def remove_device(db: Session, device_pk: int, actor_id: int) -> None:
    row = db.get(DeviceNode, device_pk)
    if row is None:
        raise AppError("Device not found", 404)
    _guard(
        db,
        "device",
        select(VerificationSession.id).where(VerificationSession.device_node_id == row.id),
        select(AttendanceRecord.id).where(AttendanceRecord.device_node_id == row.id),
        select(DeviceEvent.id).where(DeviceEvent.device_node_id == row.id),
    )
    _finish(db, row, actor_id, "device.deleted", "device_node", {"device_id": row.device_id}, "device")


def remove_card(db: Session, card_id: int, actor_id: int) -> None:
    row = db.get(RFIDCard, card_id)
    if row is None:
        raise AppError("RFID card not found", 404)
    _guard(
        db,
        "RFID card",
        select(VerificationSession.id).where(VerificationSession.card_uid == row.card_uid),
    )
    # Assignment events keep card_uid. The foreign key nulls card_id and the event stays.
    _finish(db, row, actor_id, "rfid.deleted", "rfid_card", {"card_uid": row.card_uid}, "RFID card")


def remove_membership(db: Session, assignment_id: int, actor_id: int) -> None:
    row = db.get(StudentClassAssignment, assignment_id)
    if row is None:
        raise AppError("Class assignment not found", 404)
    _finish(
        db,
        row,
        actor_id,
        "student_class.deleted",
        "student_class_assignment",
        {"student_id": row.student_id, "school_class_id": row.school_class_id},
        "class membership",
    )


def remove_enrollment(db: Session, enrollment_id: int, actor_id: int) -> None:
    row = db.get(Enrollment, enrollment_id)
    if row is None:
        raise AppError("Enrollment not found", 404)
    _finish(
        db,
        row,
        actor_id,
        "enrollment.deleted",
        "enrollment",
        {"student_id": row.student_id, "course_id": row.course_id, "school_class_id": row.school_class_id},
        "enrollment",
    )


def remove_teacher_class(db: Session, assignment_id: int, actor_id: int) -> None:
    row = db.get(TeacherClassAssignment, assignment_id)
    if row is None:
        raise AppError("Class assignment not found", 404)
    _finish(
        db,
        row,
        actor_id,
        "teacher_class.deleted",
        "teacher_class_assignment",
        {"user_id": row.user_id, "school_class_id": row.school_class_id},
        "lecturer assignment",
    )


def remove_teacher_course(db: Session, assignment_id: int, actor_id: int) -> None:
    row = db.get(TeacherCourseAssignment, assignment_id)
    if row is None:
        raise AppError("Course assignment not found", 404)
    _finish(
        db,
        row,
        actor_id,
        "teacher_course.deleted",
        "teacher_course_assignment",
        {"user_id": row.user_id, "course_id": row.course_id, "school_class_id": row.school_class_id},
        "lecturer assignment",
    )


def remove_timetable(db: Session, entry_id: int, actor_id: int) -> None:
    row = db.get(TimetableEntry, entry_id)
    if row is None:
        raise AppError("Timetable entry not found", 404)
    _guard(
        db,
        "timetable entry",
        select(AttendanceSession.id).where(AttendanceSession.timetable_entry_id == row.id),
    )
    _finish(db, row, actor_id, "timetable.deleted", "timetable_entry", {"course_id": row.course_id}, "timetable entry")
