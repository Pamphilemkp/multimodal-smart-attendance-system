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
    deactivated = post(client, f"/api/v1/departments/{department['id']}/deactivate")
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False
    assert patch(client, f"/api/v1/departments/{department['id']}", json={"is_active": True}).status_code == 200

    program = _program(client, department["id"])
    program_update = patch(client, f"/api/v1/programs/{program['id']}", json={"degree_level": "master"})
    assert program_update.status_code == 200, program_update.text
    assert program_update.json()["degree_level"] == "master"
    program_off = post(client, f"/api/v1/programs/{program['id']}/deactivate")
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
    course_off = post(client, f"/api/v1/courses/{course.json()['id']}/deactivate")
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
    class_off = post(client, f"/api/v1/school-classes/{school_class.json()['id']}/deactivate")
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
    assert removed.status_code == 204, removed.text
    listed = client.get("/api/v1/enrollments?active_only=false")
    assert listed.status_code == 200
    assert all(item["id"] != enrollment.json()["id"] for item in listed.json())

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
    assert ended.status_code == 204, ended.text
    class_links = client.get("/api/v1/teacher-class-assignments")
    assert all(item["id"] != assignment.json()["id"] for item in class_links.json())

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
    assert course_end.status_code == 204, course_end.text
    course_links = client.get("/api/v1/teacher-course-assignments")
    assert all(item["id"] != course_assignment.json()["id"] for item in course_links.json())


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


def test_names_save_without_a_code_and_class_code_stays_required(client, admin):
    faculty = post(client, "/api/v1/academic-units", json={"name": "Faculty of Engineering", "unit_kind": "faculty"})
    assert faculty.status_code == 201, faculty.text
    assert faculty.json()["code"] is None
    coded = post(
        client,
        "/api/v1/academic-units",
        json={"name": "School of Applied Sciences", "code": "sas", "unit_kind": "school"},
    )
    assert coded.status_code == 201, coded.text
    assert coded.json()["code"] == "sas"

    first = post(
        client,
        "/api/v1/departments",
        json={"name": "Computer Engineering", "academic_unit_id": faculty.json()["id"]},
    )
    second = post(
        client,
        "/api/v1/departments",
        json={"name": "Software Engineering", "code": "", "academic_unit_id": faculty.json()["id"]},
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["code"] is None
    assert second.json()["code"] is None
    with_prefix = post(
        client,
        "/api/v1/departments",
        json={"name": "Electrical Engineering", "code": "ee", "academic_unit_id": faculty.json()["id"]},
    )
    assert with_prefix.status_code == 201, with_prefix.text
    assert with_prefix.json()["code"] == "ee"

    program = post(
        client,
        "/api/v1/programs",
        json={"name": "Computer Engineering", "department_id": first.json()["id"], "degree_level": "undergraduate"},
    )
    assert program.status_code == 201, program.text
    assert program.json()["code"] is None
    assert program.json()["degree_level"] == "undergraduate"

    year = post(
        client,
        "/api/v1/academic-years",
        json={"name": "2026-2027", "starts_on": "2026-09-07", "ends_on": "2027-08-20"},
    )
    assert year.status_code == 201, year.text
    assert year.json()["code"] is None
    semester = post(
        client,
        "/api/v1/semesters",
        json={
            "name": "Fall",
            "academic_year_id": year.json()["id"],
            "term": "fall",
            "starts_on": "2026-09-21",
            "ends_on": "2027-01-15",
        },
    )
    assert semester.status_code == 201, semester.text
    assert semester.json()["code"] is None
    assert semester.json()["term"] == "fall"

    building = post(client, "/api/v1/buildings", json={"name": "Example Hall"})
    assert building.status_code == 201, building.text
    assert building.json()["code"] is None
    room = post(
        client,
        "/api/v1/classrooms",
        json={"name": "Example Room", "location": "Fictional wing", "building_id": building.json()["id"]},
    )
    assert room.status_code == 201, room.text
    assert room.json()["code"] is None
    assert room.json()["name"] == "Example Room"

    course = post(client, "/api/v1/courses", json={"name": "Introduction to Programming", "code": " "})
    assert course.status_code == 201, course.text
    assert course.json()["code"] is None
    assert course.json()["name"] == "Introduction to Programming"
    coded_course = post(client, "/api/v1/courses", json={"name": "Calculus I", "code": "MATH 101"})
    assert coded_course.status_code == 201, coded_course.text
    assert coded_course.json()["code"] == "MATH101"

    missing = post(client, "/api/v1/school-classes", json={"name": "Studio"})
    assert missing.status_code == 422
    blank = post(client, "/api/v1/school-classes", json={"name": "Studio", "code": "   "})
    assert blank.status_code == 422
    school_class = post(client, "/api/v1/school-classes", json={"name": "Studio group", "code": "st 101"})
    assert school_class.status_code == 201, school_class.text
    assert school_class.json()["code"] == "st101"
    assert school_class.json()["name"] == "Studio group"


def test_admin_updates_and_deletes_a_department_with_no_dependents(client, admin):
    faculty = post(client, "/api/v1/academic-units", json={"name": "Faculty of Engineering", "unit_kind": "faculty"})
    assert faculty.status_code == 201, faculty.text
    department = post(
        client,
        "/api/v1/departments",
        json={"name": "Computer Engineering", "academic_unit_id": faculty.json()["id"]},
    )
    assert department.status_code == 201, department.text
    updated = patch(client, f"/api/v1/departments/{department.json()['id']}", json={"name": "Department of Computer Engineering"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Department of Computer Engineering"
    removed = delete(client, f"/api/v1/departments/{department.json()['id']}")
    assert removed.status_code == 204, removed.text
    missing = client.get(f"/api/v1/departments/{department.json()['id']}")
    assert missing.status_code == 404


def test_delete_department_used_by_a_student_or_attendance_returns_409(client, admin):
    faculty = post(client, "/api/v1/academic-units", json={"name": "Faculty of Engineering", "unit_kind": "faculty"})
    assert faculty.status_code == 201, faculty.text
    held = post(
        client,
        "/api/v1/departments",
        json={"name": "Computer Engineering", "academic_unit_id": faculty.json()["id"]},
    )
    attended = post(
        client,
        "/api/v1/departments",
        json={"name": "Software Engineering", "academic_unit_id": faculty.json()["id"]},
    )
    assert held.status_code == 201 and attended.status_code == 201
    student = post(
        client,
        "/api/v1/students",
        json={
            "student_number": "S900",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "department_id": held.json()["id"],
        },
    )
    assert student.status_code == 201, student.text
    blocked = delete(client, f"/api/v1/departments/{held.json()['id']}")
    assert blocked.status_code == 409, blocked.text
    assert "Deactivate" in blocked.json()["detail"]
    still = client.get(f"/api/v1/departments/{held.json()['id']}")
    assert still.status_code == 200
    assert still.json()["name"] == "Computer Engineering"

    marked_student = post(
        client,
        "/api/v1/students",
        json={
            "student_number": "S901",
            "first_name": "Grace",
            "last_name": "Hopper",
            "department_id": attended.json()["id"],
        },
    )
    room = post(client, "/api/v1/classrooms", json={"name": "Example Room", "location": "Fictional"})
    assert marked_student.status_code == 201 and room.status_code == 201
    marked = post(
        client,
        "/api/v1/attendance/manual",
        json={
            "student_id": marked_student.json()["id"],
            "classroom_id": room.json()["id"],
            "reason": "Kept so the department delete can be refused",
        },
    )
    assert marked.status_code == 201, marked.text
    before = client.get("/api/v1/attendance?page_size=50")
    refused = delete(client, f"/api/v1/departments/{attended.json()['id']}")
    assert refused.status_code == 409, refused.text
    assert "Deactivate" in refused.json()["detail"]
    after = client.get("/api/v1/attendance?page_size=50")
    assert after.json()["total"] == before.json()["total"]
    assert any(item["id"] == marked.json()["id"] for item in after.json()["items"])
    kept = client.get(f"/api/v1/departments/{attended.json()['id']}")
    assert kept.status_code == 200
    assert kept.json()["is_active"] is True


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
