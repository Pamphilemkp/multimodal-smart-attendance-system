"""Edit screens must read ids that older rows left null, then save a chosen value."""

from __future__ import annotations

from tests.conftest import patch, post, put


def _faculty(client):
    response = post(client, "/api/v1/academic-units", json={"name": "Faculty of Engineering", "unit_kind": "faculty"})
    assert response.status_code == 201, response.text
    return response.json()


def _department(client, unit_id, name="Computer Engineering"):
    response = post(client, "/api/v1/departments", json={"name": name, "academic_unit_id": unit_id})
    assert response.status_code == 201, response.text
    return response.json()


def _program(client, department_id, name="Computer Engineering"):
    response = post(
        client,
        "/api/v1/programs",
        json={"name": name, "department_id": department_id, "degree_level": "undergraduate"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_get_student_returns_null_ids_and_put_sets_them(client, admin):
    faculty = _faculty(client)
    department = _department(client, faculty["id"])
    program = _program(client, department["id"])
    created = post(
        client,
        "/api/v1/students",
        json={
            "student_number": "OLD-1",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "class_name": "Old group",
            "email": "ada@example.com",
        },
    )
    assert created.status_code == 201, created.text
    student_id = created.json()["id"]
    detail = client.get(f"/api/v1/students/{student_id}")
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert "department_id" in body
    assert "program_id" in body
    assert body["department_id"] is None
    assert body["program_id"] is None
    assert body["class_name"] == "Old group"
    assert body["email"] == "ada@example.com"
    assert body["is_active"] is True

    updated = put(
        client,
        f"/api/v1/students/{student_id}",
        json={"department_id": department["id"], "program_id": program["id"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["department_id"] == department["id"]
    assert updated.json()["program_id"] == program["id"]
    assert updated.json()["class_name"] == "Old group"
    assert updated.json()["email"] == "ada@example.com"
    assert updated.json()["first_name"] == "Ada"
    assert updated.json()["is_active"] is True
    assert "api_key" not in updated.text

    again = client.get(f"/api/v1/students/{student_id}")
    assert again.status_code == 200, again.text
    saved = again.json()
    assert saved["department_id"] == department["id"]
    assert saved["program_id"] == program["id"]
    assert saved["program_name"] == "Computer Engineering"
    assert saved["class_name"] == "Old group"
    assert saved["email"] == "ada@example.com"
    assert saved["is_active"] is True

    listed = client.get("/api/v1/students?q=OLD-1")
    assert listed.status_code == 200
    row = listed.json()["items"][0]
    assert row["department_id"] == department["id"]
    assert row["program_id"] == program["id"]


def test_get_student_with_a_program_returns_that_program_id(client, admin):
    faculty = _faculty(client)
    department = _department(client, faculty["id"])
    program = _program(client, department["id"], "Software Engineering")
    created = post(
        client,
        "/api/v1/students",
        json={
            "student_number": "OLD-2",
            "first_name": "Grace",
            "last_name": "Hopper",
            "department_id": department["id"],
            "program_id": program["id"],
        },
    )
    assert created.status_code == 201, created.text
    detail = client.get(f"/api/v1/students/{created.json()['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["department_id"] == department["id"]
    assert detail.json()["program_id"] == program["id"]
    assert detail.json()["program_name"] == "Software Engineering"


def test_get_class_returns_room_and_program_and_put_sets_a_room(client, admin):
    faculty = _faculty(client)
    department = _department(client, faculty["id"])
    program = _program(client, department["id"])
    bare = post(client, "/api/v1/school-classes", json={"name": "Studio", "code": "st202"})
    assert bare.status_code == 201, bare.text
    listed = client.get("/api/v1/school-classes?page_size=50")
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json()["items"] if item["id"] == bare.json()["id"])
    assert row["room_name"] is None
    assert row["program_id"] is None
    assert row["device_id"] is None
    assert row["code"] == "st202"

    placed = put(client, f"/api/v1/school-classes/{bare.json()['id']}", json={"room_name": "Lab 2"})
    assert placed.status_code == 200, placed.text
    assert placed.json()["room_name"] == "Lab 2"
    assert placed.json()["program_id"] is None
    assert placed.json()["code"] == "st202"
    assert placed.json()["name"] == "Studio"
    again = client.get("/api/v1/school-classes?page_size=50")
    saved = next(item for item in again.json()["items"] if item["id"] == bare.json()["id"])
    assert saved["room_name"] == "Lab 2"
    assert saved["program_id"] is None

    grouped = post(
        client,
        "/api/v1/school-classes",
        json={"name": "Computing", "code": "cu111", "program_id": program["id"], "room_name": "North lab"},
    )
    assert grouped.status_code == 201, grouped.text
    device = post(
        client,
        "/api/v1/devices",
        json={
            "device_id": "door-cu111",
            "name": "Door",
            "classroom_id": grouped.json()["classroom_id"],
            "device_mode": "physical",
        },
    )
    assert device.status_code == 201, device.text
    assert "api_key" not in client.get(f"/api/v1/devices/{device.json()['id']}").text
    classes = client.get("/api/v1/school-classes?page_size=50")
    linked = next(item for item in classes.json()["items"] if item["id"] == grouped.json()["id"])
    assert linked["program_id"] == program["id"]
    assert linked["room_name"] == "North lab"
    assert linked["device_id"] == device.json()["id"]
    fetched = client.get(f"/api/v1/devices/{device.json()['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["school_class_id"] == grouped.json()["id"]
    assert fetched.json()["device_mode"] == "physical"
    assert fetched.json()["device_id"] == "door-cu111"
    assert "api_key" not in fetched.json()

    moved = patch(client, f"/api/v1/school-classes/{bare.json()['id']}", json={"program_id": program["id"]})
    assert moved.status_code == 200, moved.text
    assert moved.json()["program_id"] == program["id"]
    assert moved.json()["room_name"] == "Lab 2"


def test_course_edit_can_set_program_and_department_on_an_old_row(client, admin):
    faculty = _faculty(client)
    department = _department(client, faculty["id"])
    program = _program(client, department["id"])
    created = post(client, "/api/v1/courses", json={"name": "Networks"})
    assert created.status_code == 201, created.text
    listed = client.get("/api/v1/courses?page_size=50")
    row = next(item for item in listed.json()["items"] if item["id"] == created.json()["id"])
    assert row["program_id"] is None
    assert row["department_id"] is None
    assert row["code"] is None
    updated = patch(
        client,
        f"/api/v1/courses/{created.json()['id']}",
        json={"department_id": department["id"], "program_id": program["id"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Networks"
    assert updated.json()["code"] is None
    again = client.get("/api/v1/courses?page_size=50")
    saved = next(item for item in again.json()["items"] if item["id"] == created.json()["id"])
    assert saved["department_id"] == department["id"]
    assert saved["program_id"] == program["id"]


def test_structure_and_card_edit_payloads_include_saved_ids(client, admin):
    faculty = _faculty(client)
    assert faculty["code"] is None
    assert faculty["unit_kind"] == "faculty"
    department = _department(client, faculty["id"])
    fetched_department = client.get(f"/api/v1/departments/{department['id']}")
    assert fetched_department.json()["academic_unit_id"] == faculty["id"]
    assert fetched_department.json()["code"] is None
    program = _program(client, department["id"])
    fetched_program = client.get(f"/api/v1/programs/{program['id']}")
    assert fetched_program.json()["department_id"] == department["id"]
    assert fetched_program.json()["degree_level"] == "undergraduate"
    student = post(
        client,
        "/api/v1/students",
        json={"student_number": "OLD-3", "first_name": "Lin", "last_name": "Demo", "class_name": "Year 1"},
    )
    assert student.status_code == 201, student.text
    card = post(client, "/api/v1/rfid-cards", json={"student_id": student.json()["id"], "card_uid": "ab-12"})
    assert card.status_code == 201, card.text
    assert card.json()["student_id"] == student.json()["id"]
    assert card.json()["card_uid"] == "AB12"
    edited = patch(client, f"/api/v1/rfid-cards/{card.json()['id']}", json={"card_uid": "cd 34", "is_active": True})
    assert edited.status_code == 200, edited.text
    assert edited.json()["card_uid"] == "CD34"
    assert edited.json()["student_id"] == student.json()["id"]
