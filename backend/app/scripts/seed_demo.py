"""Idempotent DEMO data for local development.

Run: python -m app.scripts.seed_demo

The real administrator path is python -m app.scripts.bootstrap_admin.
This script never resets an existing password and never prints a password.
It refuses to run when ENVIRONMENT=production. A second run matches natural
keys and leaves existing rows unchanged.

Login accounts are created only when a password is supplied:

- DEMO_ADMIN_PASSWORD creates demo.admin@demo.school.example if that email is missing.
- DEMO_LECTURER_PASSWORD creates the DEMO lecturer emails if they are missing.

Set either variable in the shell or as a line in backend/.env. This script
does not write .env. When a password is absent, academic records that do not
need a login are still inserted, and no password is invented.
"""

from __future__ import annotations

import os
import sys
from datetime import date, time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import generate_device_api_key, hash_device_key, hash_password
from app.core.timeutil import utcnow
from app.core.uid import normalize_card_uid
from app.db.session import get_session_factory
from app.models import (
    AcademicUnit,
    AcademicYear,
    Building,
    Classroom,
    Course,
    Department,
    DeviceNode,
    Enrollment,
    Program,
    RFIDCard,
    SchoolClass,
    Semester,
    Student,
    StudentClassAssignment,
    TeacherClassAssignment,
    TeacherCourseAssignment,
    TimetableEntry,
    User,
)

DEMO_ADMIN_EMAIL = "demo.admin@demo.school.example"
DEMO_LECTURERS = (
    ("demo.lecturer.one@demo.school.example", "DEMO Lecturer One"),
    ("demo.lecturer.two@demo.school.example", "DEMO Lecturer Two"),
)
DEMO_STUDENTS = (
    ("DEMO-S100", "Ada", "DEMO", "DEAD100A01"),
    ("DEMO-S200", "Grace", "DEMO", "DEAD200B02"),
    ("DEMO-S300", "Lin", "DEMO", "DEAD300C03"),
)
DEMO_COURSES = (
    ("DEMO-CS101", "DEMO Computing Basics"),
    ("DEMO-CS201", "DEMO Data Structures"),
    ("DEMO-MATH110", "DEMO Discrete Mathematics"),
)


class SeedRefused(RuntimeError):
    pass


class SeedReport:
    def __init__(self) -> None:
        self.created: list[str] = []
        self.unchanged: list[str] = []
        self.notes: list[str] = []

    def text(self) -> str:
        created = ", ".join(self.created) if self.created else "(none)"
        unchanged = ", ".join(self.unchanged) if self.unchanged else "(none)"
        lines = [
            "DEMO seed finished.",
            f"Created: {created}",
            f"Left unchanged: {unchanged}",
            *self.notes,
            "Device API keys are not printed. Rotate a key on the Devices page if firmware needs one.",
            "No attendance session was opened and no attendance row was inserted.",
        ]
        return "\n".join(lines)


def production_blocked() -> bool:
    if os.environ.get("ENVIRONMENT", "").strip().lower() == "production":
        return True
    return get_settings().environment.strip().lower() == "production"


def credential(name: str) -> str:
    value = os.environ.get(name, "")
    if value.strip():
        return value
    if os.environ.get("ENVIRONMENT", "").strip().lower() == "test":
        return ""
    return _dotenv_value(name)


def _dotenv_value(name: str) -> str:
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.is_file():
        return ""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, raw = stripped.split("=", 1)
        if key.strip() != name:
            continue
        return raw.strip().strip('"').strip("'")
    return ""


def apply(db: Session) -> SeedReport:
    if production_blocked():
        raise SeedRefused("Refusing to seed demo data because ENVIRONMENT=production.")
    report = SeedReport()
    now = utcnow()
    unit = _keep(
        db,
        report,
        "academic unit DEMO-UNIT",
        AcademicUnit,
        {"code": "DEMO-UNIT"},
        lambda: AcademicUnit(
            name="DEMO Faculty of Computing",
            code="DEMO-UNIT",
            unit_kind="faculty",
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    department = _keep(
        db,
        report,
        "department DEMO-DEPT",
        Department,
        {"code": "DEMO-DEPT"},
        lambda: Department(
            academic_unit_id=unit.id,
            name="DEMO Department of Software",
            code="DEMO-DEPT",
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    program = _keep(
        db,
        report,
        "program DEMO-PROG",
        Program,
        {"code": "DEMO-PROG"},
        lambda: Program(
            department_id=department.id,
            name="DEMO Bachelor of Computing",
            code="DEMO-PROG",
            degree_level="undergraduate",
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    year = _keep(
        db,
        report,
        "academic year DEMO-AY2026",
        AcademicYear,
        {"code": "DEMO-AY2026"},
        lambda: AcademicYear(
            name="DEMO Academic Year 2026-2027",
            code="DEMO-AY2026",
            starts_on=date(2026, 9, 1),
            ends_on=date(2027, 6, 30),
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    semester = _keep(
        db,
        report,
        "semester DEMO-FALL2026",
        Semester,
        {"code": "DEMO-FALL2026"},
        lambda: Semester(
            academic_year_id=year.id,
            name="DEMO Fall 2026",
            code="DEMO-FALL2026",
            term="fall",
            starts_on=date(2026, 9, 14),
            ends_on=date(2027, 1, 15),
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    school_class = _keep(
        db,
        report,
        "class DEMO-COHORT-A",
        SchoolClass,
        {"code": "DEMO-COHORT-A"},
        lambda: SchoolClass(
            program_id=program.id,
            name="DEMO Cohort A",
            code="DEMO-COHORT-A",
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    courses: dict[str, Course] = {}
    for code, name in DEMO_COURSES:
        courses[code] = _keep(
            db,
            report,
            f"course {code}",
            Course,
            {"code": code},
            lambda code=code, name=name: Course(
                code=code,
                name=name,
                description="DEMO example course. Not a real CIU offering.",
                department_id=department.id,
                program_id=program.id,
                semester_id=semester.id,
                is_active=True,
                created_at=now,
                updated_at=now,
            ),
        )
    building = _keep(
        db,
        report,
        "building DEMO-NORTH",
        Building,
        {"code": "DEMO-NORTH"},
        lambda: Building(
            name="DEMO North Hall",
            code="DEMO-NORTH",
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    room = _keep(
        db,
        report,
        "classroom DEMO-ROOM-A",
        Classroom,
        {"code": "DEMO-ROOM-A"},
        lambda: Classroom(
            building_id=building.id,
            name="DEMO Room A",
            code="DEMO-ROOM-A",
            location="Fictional room in DEMO North Hall. Not a CIU room.",
            is_active=True,
            created_at=now,
            updated_at=now,
        ),
    )
    if school_class.classroom_id != room.id:
        school_class.classroom_id = room.id
    _keep(
        db,
        report,
        "device DEMO-NODE-A",
        DeviceNode,
        {"device_id": "DEMO-NODE-A"},
        lambda: DeviceNode(
            device_id="DEMO-NODE-A",
            name="DEMO Room A reader",
            classroom_id=room.id,
            device_type="esp32_node",
            device_mode="simulation",
            camera_capture_url=None,
            api_key_hash=hash_device_key(generate_device_api_key()),
            is_active=True,
            created_at=now,
        ),
    )
    students: list[Student] = []
    for number, first, last, uid in DEMO_STUDENTS:
        student = _keep(
            db,
            report,
            f"student {number}",
            Student,
            {"student_number": number},
            lambda number=number, first=first, last=last, department_id=department.id, program_id=program.id, department_name=department.name: Student(
                student_number=number,
                first_name=first,
                last_name=last,
                class_name=department_name,
                department_id=department_id,
                program_id=program_id,
                email=f"{number.lower()}@demo.school.example",
                is_active=True,
                created_at=now,
                updated_at=now,
            ),
        )
        students.append(student)
        normalized = normalize_card_uid(uid)
        existing_card = db.scalar(select(RFIDCard).where(RFIDCard.card_uid == normalized))
        label = f"card {normalized}"
        if existing_card is None:
            db.add(
                RFIDCard(
                    student_id=student.id,
                    card_uid=normalized,
                    is_active=True,
                    assigned_at=now,
                )
            )
            db.flush()
            report.created.append(label)
        else:
            report.unchanged.append(label)
            if existing_card.student_id != student.id:
                report.notes.append(f"Card {normalized} already exists and was not reassigned.")
        _link_class(db, report, student.id, school_class.id, now)
        for code in ("DEMO-CS101", "DEMO-CS201"):
            _enroll(db, report, student.id, courses[code].id, school_class.id, now)
    _enroll(db, report, students[2].id, courses["DEMO-MATH110"].id, school_class.id, now)

    admin_password = credential("DEMO_ADMIN_PASSWORD")
    _maybe_user(
        db,
        report,
        DEMO_ADMIN_EMAIL,
        "DEMO Administrator",
        "administrator",
        admin_password,
        "DEMO_ADMIN_PASSWORD",
        (
            "DEMO_ADMIN_PASSWORD is not set, so demo.admin@demo.school.example was not created. "
            "python -m app.scripts.bootstrap_admin is the real administrator path. "
            "This script does not reset an existing administrator password."
        ),
    )
    lecturers = _lecturers(db, report, now)
    if lecturers:
        _assign_teacher(db, report, lecturers[0].id, school_class.id, courses["DEMO-CS101"].id, now)
        _timetable(
            db,
            report,
            courses["DEMO-CS101"].id,
            school_class.id,
            lecturers[0].id,
            room.id,
            0,
            time(9, 0),
            time(9, 45),
            semester.starts_on,
            semester.ends_on,
            now,
        )
        if len(lecturers) > 1:
            _assign_teacher(db, report, lecturers[1].id, school_class.id, courses["DEMO-CS201"].id, now)
            _timetable(
                db,
                report,
                courses["DEMO-CS201"].id,
                school_class.id,
                lecturers[1].id,
                room.id,
                1,
                time(10, 0),
                time(10, 45),
                semester.starts_on,
                semester.ends_on,
                now,
            )
    else:
        report.notes.append("No DEMO lecturer account is available, so timetable entries and teacher assignments were skipped.")
    db.commit()
    return report


def _lecturers(db: Session, report: SeedReport, now) -> list[User]:
    password = credential("DEMO_LECTURER_PASSWORD")
    found: list[User] = []
    if not password:
        report.notes.append(
            "DEMO_LECTURER_PASSWORD is not set, so no new DEMO lecturer login was created. "
            "Academic records that do not need a password are still saved. "
            "This script does not invent a password."
        )
    for email, full_name in DEMO_LECTURERS:
        user = _maybe_user(
            db,
            report,
            email,
            full_name,
            "teacher",
            password,
            "DEMO_LECTURER_PASSWORD",
            "",
        )
        if user is not None:
            found.append(user)
    return found


def _maybe_user(
    db: Session,
    report: SeedReport,
    email: str,
    full_name: str,
    role: str,
    password: str,
    password_name: str,
    missing_note: str,
) -> User | None:
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        report.unchanged.append(f"user {email}")
        report.notes.append(f"{email} already exists. The password was not changed.")
        return existing
    if not password:
        if missing_note:
            report.notes.append(missing_note)
        return None
    if len(password) < 12:
        report.notes.append(
            f"{password_name} must be at least 12 characters, so no login was created for {email}. The value was not printed."
        )
        return None
    now = utcnow()
    user = User(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()
    report.created.append(f"user {email}")
    report.notes.append(f"Created {role} {email}. The password was not printed.")
    return user


def _link_class(db: Session, report: SeedReport, student_id: int, school_class_id: int, now) -> None:
    label = f"class membership {student_id}:{school_class_id}"
    existing = db.scalar(
        select(StudentClassAssignment).where(
            StudentClassAssignment.student_id == student_id,
            StudentClassAssignment.school_class_id == school_class_id,
        )
    )
    if existing is not None:
        report.unchanged.append(label)
        return
    db.add(
        StudentClassAssignment(
            student_id=student_id,
            school_class_id=school_class_id,
            is_active=True,
            assigned_at=now,
        )
    )
    db.flush()
    report.created.append(label)


def _enroll(db: Session, report: SeedReport, student_id: int, course_id: int, school_class_id: int, now) -> None:
    label = f"enrollment {student_id}:{course_id}:{school_class_id}"
    existing = db.scalar(
        select(Enrollment).where(
            Enrollment.student_id == student_id,
            Enrollment.course_id == course_id,
            Enrollment.school_class_id == school_class_id,
        )
    )
    if existing is not None:
        report.unchanged.append(label)
        return
    db.add(
        Enrollment(
            student_id=student_id,
            course_id=course_id,
            school_class_id=school_class_id,
            is_active=True,
            enrolled_at=now,
        )
    )
    db.flush()
    report.created.append(label)


def _assign_teacher(db: Session, report: SeedReport, user_id: int, school_class_id: int, course_id: int, now) -> None:
    class_label = f"teacher class {user_id}:{school_class_id}"
    existing_class = db.scalar(
        select(TeacherClassAssignment).where(
            TeacherClassAssignment.user_id == user_id,
            TeacherClassAssignment.school_class_id == school_class_id,
        )
    )
    if existing_class is None:
        db.add(
            TeacherClassAssignment(
                user_id=user_id,
                school_class_id=school_class_id,
                is_active=True,
                assigned_at=now,
            )
        )
        db.flush()
        report.created.append(class_label)
    else:
        report.unchanged.append(class_label)
    course_label = f"teacher course {user_id}:{course_id}:{school_class_id}"
    existing_course = db.scalar(
        select(TeacherCourseAssignment).where(
            TeacherCourseAssignment.user_id == user_id,
            TeacherCourseAssignment.course_id == course_id,
            TeacherCourseAssignment.school_class_id == school_class_id,
        )
    )
    if existing_course is None:
        db.add(
            TeacherCourseAssignment(
                user_id=user_id,
                course_id=course_id,
                school_class_id=school_class_id,
                is_active=True,
                assigned_at=now,
            )
        )
        db.flush()
        report.created.append(course_label)
    else:
        report.unchanged.append(course_label)


def _timetable(
    db: Session,
    report: SeedReport,
    course_id: int,
    school_class_id: int,
    teacher_user_id: int,
    classroom_id: int,
    day_of_week: int,
    start_time: time,
    end_time: time,
    valid_from: date,
    valid_until: date,
    now,
) -> None:
    label = f"timetable {course_id}:{day_of_week}:{start_time.isoformat()}"
    existing = db.scalar(
        select(TimetableEntry).where(
            TimetableEntry.course_id == course_id,
            TimetableEntry.school_class_id == school_class_id,
            TimetableEntry.classroom_id == classroom_id,
            TimetableEntry.day_of_week == day_of_week,
            TimetableEntry.start_time == start_time,
        )
    )
    if existing is not None:
        report.unchanged.append(label)
        return
    db.add(
        TimetableEntry(
            course_id=course_id,
            school_class_id=school_class_id,
            teacher_user_id=teacher_user_id,
            classroom_id=classroom_id,
            day_of_week=day_of_week,
            start_time=start_time,
            end_time=end_time,
            valid_from=valid_from,
            valid_until=valid_until,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
    )
    db.flush()
    report.created.append(label)


def _keep(db: Session, report: SeedReport, label: str, model, filters: dict, factory):
    statement = select(model)
    for key, value in filters.items():
        statement = statement.where(getattr(model, key) == value)
    row = db.scalar(statement)
    if row is not None:
        report.unchanged.append(label)
        return row
    row = factory()
    db.add(row)
    db.flush()
    report.created.append(label)
    return row


def main() -> int:
    if production_blocked():
        print("Refusing to seed demo data because ENVIRONMENT=production.", file=sys.stderr)
        return 2
    db = get_session_factory()()
    try:
        report = apply(db)
    except SeedRefused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print(report.text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
