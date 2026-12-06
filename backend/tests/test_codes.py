"""Short codes keep typed order and case, and lose internal spaces on write."""

import pytest

from app.core.codes import normalize_short_code, require_short_code
from app.core.errors import AppError
from tests.conftest import patch, post


def test_normalize_short_code_keeps_order_and_case():
    assert normalize_short_code("st 101") == "st101"
    assert normalize_short_code("  ST 101  ") == "ST101"
    assert normalize_short_code("st\t101") == "st101"
    assert normalize_short_code("st\u00a0101") == "st101"
    assert normalize_short_code("101 st") == "101st"
    assert normalize_short_code("   ") == ""
    assert normalize_short_code(None) == ""


def test_require_short_code_rejects_blank():
    with pytest.raises(AppError) as raised:
        require_short_code("   ")
    assert raised.value.status_code == 422


def test_class_course_room_and_building_codes_drop_spaces_on_write(client, admin):
    created = post(client, "/api/v1/school-classes", json={"name": "Studio  Art", "code": "  st 101  "})
    assert created.status_code == 201, created.text
    assert created.json()["code"] == "st101"
    assert created.json()["name"] == "Studio  Art"

    duplicate = post(client, "/api/v1/school-classes", json={"name": "Other", "code": "st101"})
    assert duplicate.status_code == 409

    kept_case = post(client, "/api/v1/school-classes", json={"name": "Other", "code": "ST 101"})
    assert kept_case.status_code == 201, kept_case.text
    assert kept_case.json()["code"] == "ST101"

    updated = patch(client, f"/api/v1/school-classes/{created.json()['id']}", json={"code": " st 102 "})
    assert updated.status_code == 200, updated.text
    assert updated.json()["code"] == "st102"
    assert updated.json()["name"] == "Studio  Art"

    blank = post(client, "/api/v1/school-classes", json={"name": "Empty", "code": "   "})
    assert blank.status_code == 422

    course = post(
        client,
        "/api/v1/courses",
        json={"name": "Intro Structures", "code": " cs 101 ", "description": "Week 1 lab notes"},
    )
    assert course.status_code == 201, course.text
    assert course.json()["code"] == "cs101"
    assert course.json()["description"] == "Week 1 lab notes"

    course_update = patch(client, f"/api/v1/courses/{course.json()['id']}", json={"code": " CS 102 "})
    assert course_update.status_code == 200, course_update.text
    assert course_update.json()["code"] == "CS102"
    assert course_update.json()["description"] == "Week 1 lab notes"

    building = post(client, "/api/v1/buildings", json={"name": "North Hall", "code": " b 2 "})
    assert building.status_code == 201, building.text
    assert building.json()["code"] == "b2"
    assert building.json()["name"] == "North Hall"

    room = post(
        client,
        "/api/v1/classrooms",
        json={"name": "Lab One", "code": " lab 1 ", "location": "North wing", "building_id": building.json()["id"]},
    )
    assert room.status_code == 201, room.text
    assert room.json()["code"] == "lab1"
    assert room.json()["name"] == "Lab One"
    assert room.json()["location"] == "North wing"

    room_update = patch(client, f"/api/v1/classrooms/{room.json()['id']}", json={"code": "  RM 3 "})
    assert room_update.status_code == 200, room_update.text
    assert room_update.json()["code"] == "RM3"
    assert room_update.json()["location"] == "North wing"

    spaced_device = post(
        client,
        "/api/v1/devices",
        json={"device_id": "st 101", "name": "Door", "device_type": "esp32_node"},
    )
    assert spaced_device.status_code == 422

    device = post(
        client,
        "/api/v1/devices",
        json={"device_id": "node-01", "name": "Door node", "device_type": "esp32_node"},
    )
    assert device.status_code == 201, device.text
    assert device.json()["device_id"] == "node-01"

    student = post(
        client,
        "/api/v1/students",
        json={
            "student_number": "S100",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "class_name": "Year 10",
        },
    )
    assert student.status_code == 201, student.text
    assert student.json()["first_name"] == "Ada"
    assert student.json()["last_name"] == "Lovelace"
    assert student.json()["class_name"] == "Year 10"


def test_the_same_course_or_program_name_is_rejected(client, admin):
    first = post(client, "/api/v1/courses", json={"name": "HISTORY OF CIVILIZATION", "code": "HIST100"})
    assert first.status_code == 201, first.text
    again = post(client, "/api/v1/courses", json={"name": "history of civilization", "code": "HIST200"})
    assert again.status_code == 409
    assert "already exists" in again.json()["detail"].lower()

    faculty = post(client, "/api/v1/academic-units", json={"name": "Faculty of Engineering", "unit_kind": "faculty"})
    assert faculty.status_code == 201, faculty.text
    duplicate_faculty = post(client, "/api/v1/academic-units", json={"name": "faculty of engineering", "unit_kind": "school"})
    assert duplicate_faculty.status_code == 409
    department = post(client, "/api/v1/departments", json={"name": "Computer Engineering", "academic_unit_id": faculty.json()["id"]})
    assert department.status_code == 201, department.text
    program = post(
        client,
        "/api/v1/programs",
        json={"name": "Software Engineering", "department_id": department.json()["id"], "degree_level": "undergraduate"},
    )
    assert program.status_code == 201, program.text
    duplicate_program = post(
        client,
        "/api/v1/programs",
        json={"name": "software engineering", "department_id": department.json()["id"], "degree_level": "master"},
    )
    assert duplicate_program.status_code == 409
    assert "already exists" in duplicate_program.json()["detail"].lower()
