"""DEMO seed, additive campus migration, and building links."""

from __future__ import annotations

from sqlalchemy import func, select, text

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models import (
    AcademicUnit,
    AttendanceRecord,
    Building,
    Classroom,
    Course,
    DeviceNode,
    Program,
    SchoolClass,
    Student,
    TimetableEntry,
    User,
)
from app.scripts import seed_demo
from tests.conftest import make_user, post


def _count(model) -> int:
    db = get_session_factory()()
    try:
        return int(db.scalar(select(func.count()).select_from(model)) or 0)
    finally:
        db.close()


def _one(model, **filters):
    db = get_session_factory()()
    try:
        statement = select(model)
        for key, value in filters.items():
            statement = statement.where(getattr(model, key) == value)
        return db.scalar(statement)
    finally:
        db.close()


def test_seed_refuses_production(client, monkeypatch):
    monkeypatch.delenv("DEMO_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_LECTURER_PASSWORD", raising=False)
    settings = get_settings()
    settings.environment = "production"
    try:
        assert seed_demo.main() == 2
        db = get_session_factory()()
        try:
            assert seed_demo.production_blocked()
            try:
                seed_demo.apply(db)
                raise AssertionError("apply should refuse production")
            except seed_demo.SeedRefused:
                db.rollback()
        finally:
            db.close()
    finally:
        settings.environment = "test"
    assert _one(Student, student_number="DEMO-S100") is None


def test_seed_without_passwords_is_idempotent(client, monkeypatch):
    monkeypatch.delenv("DEMO_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("DEMO_LECTURER_PASSWORD", raising=False)
    db = get_session_factory()()
    try:
        first = seed_demo.apply(db)
        second = seed_demo.apply(db)
    finally:
        db.close()
    assert "user demo.admin@demo.school.example" not in first.created
    assert _one(User, email="demo.admin@demo.school.example") is None
    assert _one(User, email="demo.lecturer.one@demo.school.example") is None
    assert _count(TimetableEntry) == 0
    assert _count(AttendanceRecord) == 0
    student = _one(Student, student_number="DEMO-S100")
    assert student is not None
    assert student.last_name == "DEMO"
    room = _one(Classroom, code="DEMO-ROOM-A")
    building = _one(Building, code="DEMO-NORTH")
    assert room.building_id == building.id
    assert building.name == "DEMO North Hall"
    course = _one(Course, code="DEMO-CS101")
    program = _one(Program, code="DEMO-PROG")
    unit = _one(AcademicUnit, code="DEMO-UNIT")
    school_class = _one(SchoolClass, code="DEMO-COHORT-A")
    assert course.program_id == program.id
    assert course.department_id is not None
    assert course.semester_id is not None
    assert school_class.program_id == program.id
    assert school_class.classroom_id == room.id
    assert unit.code == "DEMO-UNIT"
    device = _one(DeviceNode, device_id="DEMO-NODE-A")
    assert device.classroom_id == room.id
    assert device.api_key_hash
    assert second.created == []
    assert _count(Student) == 3
    assert "password" not in first.text().lower() or "does not" in first.text().lower()
    assert "DEMO_ADMIN_PASSWORD is not set" in first.text()
    assert "bootstrap_admin" in first.text()
    joined = first.text() + second.text()
    assert "api_key" not in joined


def test_seed_creates_logins_once_and_does_not_reset_passwords(client, monkeypatch):
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "demo-admin-pass-1")
    monkeypatch.setenv("DEMO_LECTURER_PASSWORD", "demo-lecturer-pass-1")
    db = get_session_factory()()
    try:
        first = seed_demo.apply(db)
    finally:
        db.close()
    admin = _one(User, email="demo.admin@demo.school.example")
    lecturer = _one(User, email="demo.lecturer.one@demo.school.example")
    device = _one(DeviceNode, device_id="DEMO-NODE-A")
    assert admin.role == "administrator"
    assert lecturer.role == "teacher"
    assert _count(TimetableEntry) == 2
    admin_hash = admin.password_hash
    lecturer_hash = lecturer.password_hash
    device_hash = device.api_key_hash
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "demo-admin-pass-2-changed")
    monkeypatch.setenv("DEMO_LECTURER_PASSWORD", "demo-lecturer-pass-2-changed")
    db = get_session_factory()()
    try:
        second = seed_demo.apply(db)
    finally:
        db.close()
    assert second.created == []
    assert _one(User, email=admin.email).password_hash == admin_hash
    assert _one(User, email=lecturer.email).password_hash == lecturer_hash
    assert _one(DeviceNode, device_id="DEMO-NODE-A").api_key_hash == device_hash
    text = first.text() + "\n" + second.text()
    assert "demo-admin-pass-1" not in text
    assert "demo-admin-pass-2-changed" not in text
    assert "demo-lecturer-pass-1" not in text
    assert "The password was not printed." in text
    assert "The password was not changed." in text
    assert _count(Student) == 3
    assert _count(AttendanceRecord) == 0


def test_seed_does_not_replace_an_existing_admin_password(client, monkeypatch):
    make_user("demo.admin@demo.school.example", "administrator", "Existing Admin")
    original = _one(User, email="demo.admin@demo.school.example").password_hash
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "a-different-demo-password")
    monkeypatch.delenv("DEMO_LECTURER_PASSWORD", raising=False)
    db = get_session_factory()()
    try:
        report = seed_demo.apply(db)
    finally:
        db.close()
    assert _one(User, email="demo.admin@demo.school.example").password_hash == original
    assert "demo.admin@demo.school.example already exists" in report.text()
    assert "a-different-demo-password" not in report.text()


def test_short_demo_password_is_skipped(client, monkeypatch):
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "too-short")
    monkeypatch.delenv("DEMO_LECTURER_PASSWORD", raising=False)
    db = get_session_factory()()
    try:
        report = seed_demo.apply(db)
    finally:
        db.close()
    assert _one(User, email="demo.admin@demo.school.example") is None
    assert "at least 12 characters" in report.text()
    assert "too-short" not in report.text()


def test_building_can_be_linked_to_a_room(client, admin):
    created = post(client, "/api/v1/buildings", json={"name": "DEMO North Hall", "code": "demo-north"})
    assert created.status_code == 201, created.text
    assert created.json()["code"] == "demo-north"
    assert created.json()["name"] == "DEMO North Hall"
    duplicate = post(client, "/api/v1/buildings", json={"name": "Again", "code": " demo-north "})
    assert duplicate.status_code == 409
    room = post(
        client,
        "/api/v1/classrooms",
        json={"name": "DEMO Room A", "code": "DEMO-ROOM-A", "building_id": created.json()["id"], "location": "Fictional"},
    )
    assert room.status_code == 201, room.text
    assert room.json()["building_id"] == created.json()["id"]
    missing = post(client, "/api/v1/classrooms", json={"name": "Orphan", "code": "ORPHAN", "building_id": 99999})
    assert missing.status_code == 404


def test_migration_0003_keeps_existing_rows(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "copy.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    config = Config("alembic.ini")
    command.upgrade(config, "0002_academic")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (full_name, email, password_hash, role, is_active, created_at, updated_at) "
                "VALUES ('Kept Admin', 'kept@example.com', 'hash', 'administrator', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO classrooms (name, code, location, is_active, created_at, updated_at) "
                "VALUES ('Kept Room', 'KEPT', 'wing', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO students (student_number, first_name, last_name, class_name, is_active, created_at, updated_at) "
                "VALUES ('KEEP1', 'Kept', 'Student', 'Old', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
            )
        )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        email = connection.execute(text("SELECT email FROM users WHERE email = 'kept@example.com'")).scalar_one()
        code = connection.execute(text("SELECT code FROM classrooms WHERE code = 'KEPT'")).scalar_one()
        building_id = connection.execute(text("SELECT building_id FROM classrooms WHERE code = 'KEPT'")).scalar_one()
        student = connection.execute(text("SELECT student_number FROM students WHERE student_number = 'KEEP1'")).scalar_one()
        tables = {row[0] for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'"))}
    engine.dispose()
    assert email == "kept@example.com"
    assert code == "KEPT"
    assert building_id is None
    assert student == "KEEP1"
    for name in ("buildings", "academic_units", "departments", "programs", "academic_years", "semesters"):
        assert name in tables
