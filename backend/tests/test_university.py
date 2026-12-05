"""Administrator CRUD for the CIU-style academic hierarchy."""

from __future__ import annotations

from sqlalchemy import text

from tests.conftest import PASSWORD, csrf_headers, delete, login, patch, post


def _logout(client):
    assert client.post("/api/v1/auth/logout", headers=csrf_headers(client)).status_code == 200


def _faculty(client, name="Faculty of Engineering", code="ENG"):
    response = post(client, "/api/v1/academic-units", json={"name": name, "code": code, "unit_kind": "faculty"})
    assert response.status_code == 201, response.text
    return response.json()


def _department(client, unit_id, name="Computer Engineering", code="CE"):
    response = post(
        client,
        "/api/v1/departments",
        json={"name": name, "code": code, "academic_unit_id": unit_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _program(client, department_id, name="Computer Engineering", code="CE-BS"):
    response = post(
        client,
        "/api/v1/programs",
        json={"name": name, "code": code, "department_id": department_id, "degree_level": "undergraduate"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_admin_creates_updates_and_deactivates_department_program_course_and_class(client, admin):
    faculty = _faculty(client)
    renamed = patch(client, f"/api/v1/academic-units/{faculty['id']}", json={"name": "Faculty of Engineering"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["unit_kind"] == "faculty"

    department = _department(client, faculty["id"])
    updated = patch(client, f"/api/v1/departments/{department['id']}", json={"name": "Department of Computer Engineering"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Department of Computer Engineering"
    deactivated = delete(client, f"/api/v1/departments/{department['id']}")
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False
    assert patch(client, f"/api/v1/departments/{department['id']}", json={"is_active": True}).status_code == 200

    program = _program(client, department["id"])
    program_update = patch(client, f"/api/v1/programs/{program['id']}", json={"degree_level": "master"})
    assert program_update.status_code == 200, program_update.text
    assert program_update.json()["degree_level"] == "master"
    program_off = delete(client, f"/api/v1/programs/{program['id']}")
    assert program_off.status_code == 200
    assert program_off.json()["is_active"] is False
    assert patch(client, f"/api/v1/programs/{program['id']}", json={"is_active": True, "degree_level": "undergraduate"}).status_code == 200

    course = post(
        client,
        "/api/v1/courses",
        json={"name": "Programming", "code": "CMPE 101", "department_id": department["id"], "program_id": program["id"]},
    )
    assert course.status_code == 201, course.text
    assert course.json()["code"] == "CMPE101"
    assert course.json()["department_id"] == department["id"]
    course_update = patch(client, f"/api/v1/courses/{course.json()['id']}", json={"name": "Introduction to Programming"})
    assert course_update.status_code == 200
    assert course_update.json()["name"] == "Introduction to Programming"
    course_off = delete(client, f"/api/v1/courses/{course.json()['id']}")
    assert course_off.status_code == 200
    assert course_off.json()["is_active"] is False

    school_class = post(
        client,
        "/api/v1/school-classes",
        json={"name": "Studio group", "code": "st 101", "program_id": program["id"]},
    )
    assert school_class.status_code == 201, school_class.text
    assert school_class.json()["code"] == "st101"
    assert school_class.json()["program_id"] == program["id"]
    class_update = patch(client, f"/api/v1/school-classes/{school_class.json()['id']}", json={"name": "Studio one"})
    assert class_update.status_code == 200
    assert class_update.json()["code"] == "st101"
    class_off = delete(client, f"/api/v1/school-classes/{school_class.json()['id']}")
    assert class_off.status_code == 200
    assert class_off.json()["is_active"] is False


def test_admin_updates_and_removes_enrollment_and_teacher_assignment(client, admin):
    faculty = _faculty(client, "Faculty of Arts and Sciences", "FAS")
    department = _department(client, faculty["id"], "Mathematics", "MATH-DEPT")
    program = _program(client, department["id"], "Mathematics", "MATH-BS")
    student = post(
        client,
        "/api/v1/students",
        json={
            "student_number": "S300",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "department_id": department["id"],
            "program_id": program["id"],
        },
    )
    assert student.status_code == 201, student.text
    first_class = post(client, "/api/v1/school-classes", json={"name": "Studio", "code": "st202", "program_id": program["id"]})
    second_class = post(client, "/api/v1/school-classes", json={"name": "Computing", "code": "cu111", "program_id": program["id"]})
    assert first_class.status_code == 201 and second_class.status_code == 201
    assert post(client, f"/api/v1/school-classes/{first_class.json()['id']}/students", json={"student_id": student.json()["id"]}).status_code == 201
    assert post(client, f"/api/v1/school-classes/{second_class.json()['id']}/students", json={"student_id": student.json()["id"]}).status_code == 201
    first_course = post(client, "/api/v1/courses", json={"name": "Calculus", "code": "MATH101", "department_id": department["id"]})
    second_course = post(client, "/api/v1/courses", json={"name": "Algebra", "code": "MATH102", "department_id": department["id"]})
    assert first_course.status_code == 201 and second_course.status_code == 201
    enrollment = post(
        client,
        f"/api/v1/courses/{first_course.json()['id']}/enrollments",
        json={"student_id": student.json()["id"], "school_class_id": second_class.json()["id"]},
    )
    assert enrollment.status_code == 201, enrollment.text
    moved = patch(
        client,
        f"/api/v1/enrollments/{enrollment.json()['id']}",
        json={"course_id": second_course.json()["id"], "school_class_id": second_class.json()["id"]},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["course_id"] == second_course.json()["id"]
    removed = delete(client, f"/api/v1/enrollments/{enrollment.json()['id']}")
    assert removed.status_code == 200, removed.text
    assert removed.json()["is_active"] is False

    teacher = post(
        client,
        "/api/v1/users",
        json={"full_name": "Lecturer One", "email": "lecturer@example.com", "password": PASSWORD, "role": "teacher"},
    )
    assert teacher.status_code == 201, teacher.text
    assignment = post(
        client,
        "/api/v1/teacher-class-assignments",
        json={"user_id": teacher.json()["id"], "school_class_id": first_class.json()["id"]},
    )
    assert assignment.status_code == 201, assignment.text
    reassigned = patch(
        client,
        f"/api/v1/teacher-class-assignments/{assignment.json()['id']}",
        json={"school_class_id": second_class.json()["id"]},
    )
    assert reassigned.status_code == 200, reassigned.text
    assert reassigned.json()["school_class_id"] == second_class.json()["id"]
    ended = delete(client, f"/api/v1/teacher-class-assignments/{assignment.json()['id']}")
    assert ended.status_code == 200
    assert ended.json()["is_active"] is False

    course_assignment = post(
        client,
        "/api/v1/teacher-course-assignments",
        json={
            "user_id": teacher.json()["id"],
            "course_id": first_course.json()["id"],
            "school_class_id": second_class.json()["id"],
        },
    )
    assert course_assignment.status_code == 201, course_assignment.text
    course_move = patch(
        client,
        f"/api/v1/teacher-course-assignments/{course_assignment.json()['id']}",
        json={"course_id": second_course.json()["id"]},
    )
    assert course_move.status_code == 200, course_move.text
    assert course_move.json()["course_id"] == second_course.json()["id"]
    course_end = delete(client, f"/api/v1/teacher-course-assignments/{course_assignment.json()['id']}")
    assert course_end.status_code == 200
    assert course_end.json()["is_active"] is False


def test_teacher_cannot_delete_a_department_or_another_faculty(client, admin):
    engineering = _faculty(client, "Faculty of Engineering", "ENG2")
    arts = _faculty(client, "Faculty of Arts and Sciences", "FAS2")
    department = _department(client, engineering["id"], "Software Engineering", "SE")
    program = _program(client, department["id"], "Software Engineering", "SE-BS")
    teacher = post(
        client,
        "/api/v1/users",
        json={"full_name": "Lecturer Two", "email": "lecturer.two@example.com", "password": PASSWORD, "role": "teacher"},
    )
    assert teacher.status_code == 201, teacher.text
    _logout(client)
    assert login(client, "lecturer.two@example.com").status_code == 200
    assert delete(client, f"/api/v1/departments/{department['id']}").status_code == 403
    assert delete(client, f"/api/v1/academic-units/{arts['id']}").status_code == 403
    assert delete(client, f"/api/v1/programs/{program['id']}").status_code == 403
    assert delete(client, f"/api/v1/academic-units/{engineering['id']}").status_code == 403
    assert post(client, "/api/v1/departments", json={"name": "Blocked", "code": "NOPE", "academic_unit_id": arts["id"]}).status_code == 403
    listed = client.get("/api/v1/departments")
    assert listed.status_code == 200
    assert any(item["id"] == department["id"] and item["is_active"] for item in listed.json())


def test_student_identity_uses_department_and_not_a_class_field(client, admin):
    faculty = _faculty(client, "Faculty of Engineering", "ENG3")
    department = _department(client, faculty["id"], "Computer Engineering", "CE2")
    other = _department(client, faculty["id"], "Electrical and Electronics Engineering", "EEE")
    program = _program(client, department["id"], "Computer Engineering BS", "CE2-BS")
    created = post(
        client,
        "/api/v1/students",
        json={
            "student_number": "S410",
            "first_name": "Grace",
            "last_name": "Hopper",
            "department_id": department["id"],
            "program_id": program["id"],
            "email": "",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["department_id"] == department["id"]
    assert body["program_id"] == program["id"]
    assert body["department_name"] == "Computer Engineering"
    assert body["program_name"] == "Computer Engineering BS"
    assert body["faculty_name"] == "Faculty of Engineering"
    assert "class" not in created.request.content.decode()
    updated = patch(
        client,
        f"/api/v1/students/{body['id']}",
        json={"department_id": other["id"], "program_id": None},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["department_id"] == other["id"]
    assert updated.json()["department_name"] == "Electrical and Electronics Engineering"
    assert updated.json()["program_id"] is None
    legacy = post(
        client,
        "/api/v1/students",
        json={"student_number": "S411", "first_name": "Alan", "last_name": "Turing", "class_name": "Year 10"},
    )
    assert legacy.status_code == 201, legacy.text
    assert legacy.json()["class_name"] == "Year 10"
    assert legacy.json()["department_id"] is None


def test_migration_0004_keeps_existing_student_rows(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "kept.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    config = Config("alembic.ini")
    command.upgrade(config, "0003_structure")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO students (student_number, first_name, last_name, class_name, is_active, created_at, updated_at) "
                "VALUES ('KEEP4', 'Kept', 'Student', 'Old group', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO academic_units (name, code, is_active, created_at, updated_at) "
                "VALUES ('Kept Faculty', 'KEPT-FAC', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')"
            )
        )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT student_number, class_name, department_id, program_id FROM students WHERE student_number = 'KEEP4'")
        ).one()
        kind = connection.execute(text("SELECT unit_kind FROM academic_units WHERE code = 'KEPT-FAC'")).scalar_one()
    engine.dispose()
    assert row.student_number == "KEEP4"
    assert row.class_name == "Old group"
    assert row.department_id is None
    assert row.program_id is None
    assert kind is None
