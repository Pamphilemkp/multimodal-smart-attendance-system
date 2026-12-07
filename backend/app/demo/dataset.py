"""Deterministic, fictional demonstration dataset.

Every record is clearly marked: codes start with ``DEMO-``, names and emails are
fictional, and emails use the reserved ``example.com`` domain. The dataset has no
face templates, no attendance sessions, and no attendance rows. A face template must
come from the real enrollment workflow with a consenting participant.

``apply`` is idempotent. It matches natural keys, never overwrites a row that already
exists, never changes a password, and reports what it created, what already existed,
what it skipped, and any error.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import generate_device_api_key, hash_device_key, hash_password
from app.core.timeutil import utcnow
from app.models import (
    AcademicUnit,
    AcademicYear,
    AppSetting,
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
    User,
)

DEMO_FLAG = "demo_database"
DEMO_ADMIN_EMAIL = "demo.admin@example.com"

LECTURERS = (
    ("demo.lecturer.mulenga@example.com", "Dr. Bwalya Mulenga"),
    ("demo.lecturer.tembo@example.com", "Dr. Natasha Tembo"),
    ("demo.lecturer.zimba@example.com", "Mr. Kelvin Zimba"),
)

FACULTIES = (("DEMO-FENG", "DEMO Faculty of Engineering"), ("DEMO-FBUS", "DEMO Faculty of Business"))
DEPARTMENTS = (
    ("DEMO-CMPE", "DEMO Computer Engineering", "DEMO-FENG"),
    ("DEMO-EEE", "DEMO Electrical Engineering", "DEMO-FENG"),
    ("DEMO-BA", "DEMO Business Administration", "DEMO-FBUS"),
)
PROGRAMS = (
    ("DEMO-PRG-CE", "DEMO BSc Computer Engineering", "DEMO-CMPE", "undergraduate"),
    ("DEMO-PRG-EE", "DEMO BSc Electrical Engineering", "DEMO-EEE", "undergraduate"),
    ("DEMO-PRG-BA", "DEMO BBA Business Administration", "DEMO-BA", "undergraduate"),
    ("DEMO-PRG-MCE", "DEMO MSc Computer Engineering", "DEMO-CMPE", "master"),
)
BUILDINGS = (("DEMO-BLDG-A", "DEMO Building A (Main Campus)"), ("DEMO-BLDG-B", "DEMO Building B (Main Campus)"))
ROOMS = (
    ("DEMO-A101", "DEMO Room A101", "DEMO-BLDG-A", "Floor 1"),
    ("DEMO-A102", "DEMO Room A102", "DEMO-BLDG-A", "Floor 1"),
    ("DEMO-B201", "DEMO Room B201", "DEMO-BLDG-B", "Floor 2"),
    ("DEMO-B202", "DEMO Room B202", "DEMO-BLDG-B", "Floor 2"),
)
COURSES = (
    ("DEMO-CMPE111", "DEMO Introduction to Programming", "DEMO-CMPE", "DEMO-PRG-CE"),
    ("DEMO-CMPE211", "DEMO Data Structures", "DEMO-CMPE", "DEMO-PRG-CE"),
    ("DEMO-EEE101", "DEMO Circuit Analysis", "DEMO-EEE", "DEMO-PRG-EE"),
    ("DEMO-BA101", "DEMO Principles of Management", "DEMO-BA", "DEMO-PRG-BA"),
)
# code, name, program, room
CLASSES = (
    ("DEMO-CE-1A", "DEMO CE Section 1A", "DEMO-PRG-CE", "DEMO-A101"),
    ("DEMO-CE-1B", "DEMO CE Section 1B", "DEMO-PRG-CE", "DEMO-A102"),
    ("DEMO-EE-1A", "DEMO EE Section 1A", "DEMO-PRG-EE", "DEMO-B201"),
    ("DEMO-BA-1A", "DEMO BA Section 1A", "DEMO-PRG-BA", "DEMO-B202"),
)
# student number, first, last, program, class (or None), courses, card UID
STUDENTS = (
    ("DEMO-2601", "John", "Banda", "DEMO-PRG-CE", "DEMO-CE-1A", ("DEMO-CMPE111", "DEMO-CMPE211"), "DE000001"),
    ("DEMO-2602", "Mary", "Phiri", "DEMO-PRG-CE", "DEMO-CE-1A", ("DEMO-CMPE111", "DEMO-CMPE211"), "DE000002"),
    ("DEMO-2603", "Peter", "Kalaba", "DEMO-PRG-CE", "DEMO-CE-1A", ("DEMO-CMPE111",), "DE000003"),
    ("DEMO-2604", "Grace", "Mwansa", "DEMO-PRG-CE", "DEMO-CE-1A", ("DEMO-CMPE111",), "DE000004"),
    ("DEMO-2605", "Daniel", "Mwansa", "DEMO-PRG-CE", "DEMO-CE-1A", ("DEMO-CMPE111",), "DE000005"),
    ("DEMO-2606", "Esther", "Zulu", "DEMO-PRG-CE", "DEMO-CE-1B", ("DEMO-CMPE111",), "DE000006"),
    ("DEMO-2607", "Joseph", "Tembo", "DEMO-PRG-CE", "DEMO-CE-1B", ("DEMO-CMPE111",), "DE000007"),
    ("DEMO-2608", "Ruth", "Chanda", "DEMO-PRG-EE", "DEMO-EE-1A", ("DEMO-EEE101",), "DE000008"),
    ("DEMO-2609", "Samuel", "Mulenga", "DEMO-PRG-EE", "DEMO-EE-1A", ("DEMO-EEE101",), "DE000009"),
    ("DEMO-2610", "Agnes", "Lungu", "DEMO-PRG-BA", "DEMO-BA-1A", ("DEMO-BA101",), "DE00000A"),
    ("DEMO-2611", "Patrick", "Sakala", "DEMO-PRG-BA", "DEMO-BA-1A", ("DEMO-BA101",), "DE00000B"),
    # Registered and carded, but in no class and no course. Used to show STUDENT_NOT_ENROLLED.
    ("DEMO-2612", "Chipo", "Ngoma", "DEMO-PRG-CE", None, (), "DE00000C"),
)
# lecturer index, class, course
TEACHING = (
    (0, "DEMO-CE-1A", "DEMO-CMPE111"),
    (1, "DEMO-CE-1A", "DEMO-CMPE211"),
    (0, "DEMO-CE-1B", "DEMO-CMPE111"),
    (2, "DEMO-EE-1A", "DEMO-EEE101"),
    (2, "DEMO-BA-1A", "DEMO-BA101"),
)
# device id, name, mode, room
DEVICES = (
    ("DEMO-SIM-A101", "DEMO laptop simulator, Room A101", "simulation", "DEMO-A101"),
    ("DEMO-SIM-A102", "DEMO laptop simulator, Room A102", "simulation", "DEMO-A102"),
    ("DEMO-SIM-B201", "DEMO laptop simulator, Room B201", "simulation", "DEMO-B201"),
    ("DEMO-HW-A101", "DEMO physical terminal placeholder, Room A101", "physical", "DEMO-A101"),
)


@dataclass
class Report:
    created: list[str] = field(default_factory=list)
    existing: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    generated_passwords: dict[str, str] = field(default_factory=dict)

    def summary(self) -> dict:
        return {
            "created": len(self.created),
            "already_present": len(self.existing),
            "skipped": len(self.skipped),
            "errors": len(self.errors),
        }


def _get_or_create(db: Session, report: Report, label: str, model, filters: dict, factory):
    statement = select(model)
    for key, value in filters.items():
        statement = statement.where(getattr(model, key) == value)
    row = db.scalar(statement)
    if row is not None:
        report.existing.append(label)
        return row
    row = factory()
    db.add(row)
    db.flush()
    report.created.append(label)
    return row


def _user(db: Session, report: Report, email: str, name: str, role: str, password: str | None):
    row = db.scalar(select(User).where(User.email == email))
    if row is not None:
        report.existing.append(f"user {email}")
        return row  # An existing password is never reset.
    if not password:
        report.skipped.append(f"user {email} (no password supplied)")
        return None
    now = utcnow()
    row = User(full_name=name, email=email, password_hash=hash_password(password), role=role, is_active=True, created_at=now, updated_at=now)
    db.add(row)
    db.flush()
    report.created.append(f"user {email}")
    return row


def apply(db: Session, *, admin_password: str | None = None, lecturer_password: str | None = None) -> Report:
    report = Report()
    now = utcnow()
    try:
        _apply(db, report, now, admin_password, lecturer_password)
        db.commit()
    except Exception as exc:  # report, then let the caller see a clean rollback
        db.rollback()
        report.errors.append(f"{type(exc).__name__}: {exc}")
    return report


def _apply(db: Session, report: Report, now, admin_password, lecturer_password) -> None:
    units = {}
    for code, name in FACULTIES:
        units[code] = _get_or_create(
            db, report, f"faculty {code}", AcademicUnit, {"code": code},
            lambda code=code, name=name: AcademicUnit(name=name, code=code, unit_kind="faculty", is_active=True, created_at=now, updated_at=now),
        )
    departments = {}
    for code, name, unit_code in DEPARTMENTS:
        departments[code] = _get_or_create(
            db, report, f"department {code}", Department, {"code": code},
            lambda code=code, name=name, unit_code=unit_code: Department(academic_unit_id=units[unit_code].id, name=name, code=code, is_active=True, created_at=now, updated_at=now),
        )
    programs = {}
    for code, name, dept_code, level in PROGRAMS:
        programs[code] = _get_or_create(
            db, report, f"program {code}", Program, {"code": code},
            lambda code=code, name=name, dept_code=dept_code, level=level: Program(department_id=departments[dept_code].id, name=name, code=code, degree_level=level, is_active=True, created_at=now, updated_at=now),
        )
    year = _get_or_create(
        db, report, "academic year DEMO-AY2026", AcademicYear, {"code": "DEMO-AY2026"},
        lambda: AcademicYear(name="DEMO Academic Year 2026-2027", code="DEMO-AY2026", starts_on=date(2026, 9, 1), ends_on=date(2027, 6, 30), is_active=True, created_at=now, updated_at=now),
    )
    semester = _get_or_create(
        db, report, "semester DEMO-FALL2026", Semester, {"code": "DEMO-FALL2026"},
        lambda: Semester(academic_year_id=year.id, name="DEMO Fall 2026", code="DEMO-FALL2026", term="fall", starts_on=date(2026, 9, 14), ends_on=date(2027, 1, 15), is_active=True, created_at=now, updated_at=now),
    )
    courses = {}
    for code, name, dept_code, program_code in COURSES:
        courses[code] = _get_or_create(
            db, report, f"course {code}", Course, {"code": code},
            lambda code=code, name=name, dept_code=dept_code, program_code=program_code: Course(
                code=code, name=name, description="DEMO course. Fictional.", department_id=departments[dept_code].id,
                program_id=programs[program_code].id, semester_id=semester.id, is_active=True, created_at=now, updated_at=now,
            ),
        )
    buildings = {}
    for code, name in BUILDINGS:
        buildings[code] = _get_or_create(
            db, report, f"building {code}", Building, {"code": code},
            lambda code=code, name=name: Building(name=name, code=code, is_active=True, created_at=now, updated_at=now),
        )
    rooms = {}
    for code, name, building_code, floor in ROOMS:
        rooms[code] = _get_or_create(
            db, report, f"room {code}", Classroom, {"code": code},
            lambda code=code, name=name, building_code=building_code, floor=floor: Classroom(
                building_id=buildings[building_code].id, name=name, code=code, location=f"{floor}. Fictional room.", is_active=True, created_at=now, updated_at=now,
            ),
        )
    classes = {}
    for code, name, program_code, room_code in CLASSES:
        row = _get_or_create(
            db, report, f"class {code}", SchoolClass, {"code": code},
            lambda code=code, name=name, program_code=program_code, room_code=room_code: SchoolClass(
                program_id=programs[program_code].id, classroom_id=rooms[room_code].id, name=name, code=code, is_active=True, created_at=now, updated_at=now,
            ),
        )
        classes[code] = row
    for code, name, mode, room_code in DEVICES:
        # A demo device key is generated and discarded. A physical placeholder needs its key rotated before use.
        _get_or_create(
            db, report, f"device {code}", DeviceNode, {"device_id": code},
            lambda code=code, name=name, mode=mode, room_code=room_code: DeviceNode(
                device_id=code, name=name, classroom_id=rooms[room_code].id, device_type="laptop_simulator" if mode == "simulation" else "esp32_node",
                device_mode=mode, camera_capture_url=None, api_key_hash=hash_device_key(generate_device_api_key()), is_active=True, created_at=now,
            ),
        )

    admin = _user(db, report, DEMO_ADMIN_EMAIL, "DEMO Administrator", "administrator", admin_password)
    if admin is not None and admin_password:
        report.generated_passwords[DEMO_ADMIN_EMAIL] = admin_password
    lecturers = []
    for email, name in LECTURERS:
        lecturers.append(_user(db, report, email, name, "teacher", lecturer_password))

    students = {}
    for number, first, last, program_code, class_code, course_codes, uid in STUDENTS:
        program = programs[program_code]
        department = next(item for item in departments.values() if item.id == program.department_id)
        student = _get_or_create(
            db, report, f"student {number}", Student, {"student_number": number},
            lambda number=number, first=first, last=last, program=program, department=department: Student(
                student_number=number, first_name=first, last_name=last, class_name=department.name, department_id=department.id,
                program_id=program.id, email=f"{first.lower()}.{last.lower()}@example.com", is_active=True, created_at=now, updated_at=now,
            ),
        )
        students[number] = student
        card = db.scalar(select(RFIDCard).where(RFIDCard.card_uid == uid))
        if card is None:
            db.add(RFIDCard(student_id=student.id, card_uid=uid, is_active=True, assigned_at=now))
            db.flush()
            report.created.append(f"card {uid}")
        else:
            report.existing.append(f"card {uid}")
            if card.student_id != student.id:
                report.skipped.append(f"card {uid} belongs to another student and was not reassigned")
        if class_code is not None:
            _membership(db, report, student.id, classes[class_code].id, now)
            for course_code in course_codes:
                _enrol(db, report, student.id, courses[course_code].id, classes[class_code].id, now)
    for index, class_code, course_code in TEACHING:
        teacher = lecturers[index]
        if teacher is None:
            report.skipped.append(f"lecturer assignment {class_code}/{course_code} (no lecturer account)")
            continue
        _teach(db, report, teacher.id, classes[class_code].id, courses[course_code].id, now)

    flag = db.get(AppSetting, DEMO_FLAG)
    if flag is None:
        db.add(AppSetting(key=DEMO_FLAG, value="true", updated_at=now))
        report.created.append("demo database marker")
    else:
        report.existing.append("demo database marker")


def _membership(db, report, student_id, class_id, now):
    row = db.scalar(
        select(StudentClassAssignment).where(
            StudentClassAssignment.student_id == student_id,
            StudentClassAssignment.school_class_id == class_id,
            StudentClassAssignment.is_active.is_(True),
        )
    )
    if row is not None:
        report.existing.append(f"membership {student_id}:{class_id}")
        return
    db.add(StudentClassAssignment(student_id=student_id, school_class_id=class_id, is_active=True, assigned_at=now))
    db.flush()
    report.created.append(f"membership {student_id}:{class_id}")


def _enrol(db, report, student_id, course_id, class_id, now):
    row = db.scalar(
        select(Enrollment).where(Enrollment.student_id == student_id, Enrollment.course_id == course_id, Enrollment.is_active.is_(True))
    )
    if row is not None:
        report.existing.append(f"enrollment {student_id}:{course_id}")
        return
    db.add(Enrollment(student_id=student_id, course_id=course_id, school_class_id=class_id, is_active=True, enrolled_at=now))
    db.flush()
    report.created.append(f"enrollment {student_id}:{course_id}")


def _teach(db, report, user_id, class_id, course_id, now):
    link = db.scalar(
        select(TeacherClassAssignment).where(
            TeacherClassAssignment.user_id == user_id, TeacherClassAssignment.school_class_id == class_id, TeacherClassAssignment.is_active.is_(True)
        )
    )
    if link is None:
        db.add(TeacherClassAssignment(user_id=user_id, school_class_id=class_id, is_active=True, assigned_at=now))
        db.flush()
        report.created.append(f"lecturer-class {user_id}:{class_id}")
    else:
        report.existing.append(f"lecturer-class {user_id}:{class_id}")
    course_link = db.scalar(
        select(TeacherCourseAssignment).where(
            TeacherCourseAssignment.user_id == user_id,
            TeacherCourseAssignment.course_id == course_id,
            TeacherCourseAssignment.school_class_id == class_id,
            TeacherCourseAssignment.is_active.is_(True),
        )
    )
    if course_link is None:
        db.add(TeacherCourseAssignment(user_id=user_id, course_id=course_id, school_class_id=class_id, is_active=True, assigned_at=now))
        db.flush()
        report.created.append(f"lecturer-course {user_id}:{course_id}:{class_id}")
    else:
        report.existing.append(f"lecturer-course {user_id}:{course_id}:{class_id}")
