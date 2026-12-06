"""The scan program comes from the open session, never from the first program row."""

from __future__ import annotations

from tests.conftest import attendance_count, patch, post
from tests.fakes import make_tagged_png
from tests.test_system import _card, _student


def _simulate(client, uid, event_id, device_id, extra=None):
    body = {"device_id": device_id, "event_id": event_id, "card_uid": uid}
    if extra:
        body.update(extra)
    return post(client, "/api/v1/dev/rfid/simulate", json=body)


def _department(client):
    faculty = post(client, "/api/v1/academic-units", json={"name": "Faculty of Engineering", "unit_kind": "faculty"})
    assert faculty.status_code == 201, faculty.text
    department = post(
        client,
        "/api/v1/departments",
        json={"name": "Computer Engineering", "academic_unit_id": faculty.json()["id"]},
    )
    assert department.status_code == 201, department.text
    return department.json()


def _program(client, department_id, name):
    response = post(
        client,
        "/api/v1/programs",
        json={"name": name, "department_id": department_id, "degree_level": "undergraduate"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _class_with_room(client, code, room_name, program_id=None):
    body = {"name": f"Group {code}", "code": code, "room_name": room_name}
    if program_id is not None:
        body["program_id"] = program_id
    created = post(client, "/api/v1/school-classes", json=body)
    assert created.status_code == 201, created.text
    device = post(
        client,
        "/api/v1/devices",
        json={"device_id": f"reader-{code}", "name": f"Reader {code}", "device_type": "esp32_node"},
    )
    assert device.status_code == 201, device.text
    assigned = patch(client, f"/api/v1/school-classes/{created.json()['id']}", json={"device_id": device.json()["id"]})
    assert assigned.status_code == 200, assigned.text
    return created.json(), device.json()


def _course(client, name, program_id=None, department_id=None):
    body = {"name": name}
    if program_id is not None:
        body["program_id"] = program_id
    if department_id is not None:
        body["department_id"] = department_id
    created = post(client, "/api/v1/courses", json=body)
    assert created.status_code == 201, created.text
    return created.json()


def _person(client, number, department_id, program_id):
    response = post(
        client,
        "/api/v1/students",
        json={
            "student_number": number,
            "first_name": "Ada",
            "last_name": number,
            "class_name": "Year 1",
            "department_id": department_id,
            "program_id": program_id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _join(client, student_id, class_id, course_id):
    assert post(client, f"/api/v1/school-classes/{class_id}/students", json={"student_id": student_id}).status_code == 201
    enrolled = post(
        client,
        f"/api/v1/courses/{course_id}/enrollments",
        json={"student_id": student_id, "school_class_id": class_id},
    )
    assert enrolled.status_code == 201, enrolled.text


def _open(client, course_id, class_id, classroom_id=None):
    body = {
        "course_id": course_id,
        "school_class_id": class_id,
        "manual_reason": "Program resolution test session",
    }
    if classroom_id is not None:
        body["classroom_id"] = classroom_id
    opened = post(client, "/api/v1/attendance-sessions/open", json=body)
    assert opened.status_code == 200, opened.text
    assert opened.json()["present_count"] == 0
    return opened.json()


def test_creating_a_class_with_lab_2_returns_that_room(client, admin):
    created = post(client, "/api/v1/school-classes", json={"name": "Networks", "code": "cu111", "room_name": "Lab 2"})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["room_name"] == "Lab 2"
    assert body["classroom_id"]
    listed = client.get("/api/v1/school-classes", params={"q": "cu111"})
    assert listed.status_code == 200
    assert listed.json()["items"][0]["room_name"] == "Lab 2"

    other = post(client, "/api/v1/classrooms", json={"name": "Somewhere else"})
    assert other.status_code == 201, other.text
    device = post(
        client,
        "/api/v1/devices",
        json={"device_id": "lab-2-reader", "name": "Lab 2 reader", "device_type": "esp32_node"},
    )
    assert device.status_code == 201, device.text
    assigned = patch(client, f"/api/v1/school-classes/{body['id']}", json={"device_id": device.json()["id"]})
    assert assigned.status_code == 200, assigned.text
    course = _course(client, "Computer Networks")
    session = _open(client, course["id"], body["id"], classroom_id=other.json()["id"])
    assert session["classroom_name"] == "Lab 2"
    assert session["classroom_id"] == body["classroom_id"]
    placed = client.get(f"/api/v1/devices/{device.json()['id']}")
    assert placed.json()["classroom_id"] == session["classroom_id"]
    assert placed.json()["room_name"] == "Lab 2"


def test_scan_reports_the_course_program_not_the_first_row(client, admin):
    department = _department(client)
    program_b = _program(client, department["id"], "Program B")
    program_a = _program(client, department["id"], "Program A")
    assert program_b["id"] < program_a["id"]
    school_class, device = _class_with_room(client, "cu111", "Lab 2")
    course = _course(client, "Networks", program_id=program_a["id"], department_id=department["id"])
    student = _person(client, "S501", department["id"], program_b["id"])
    assert _card(client, student["id"], "AAAA1111").status_code == 201
    _join(client, student["id"], school_class["id"], course["id"])
    session = _open(client, course["id"], school_class["id"])
    assert session["program_name"] == "Program A"
    assert session["classroom_name"] == "Lab 2"

    forced = _simulate(client, "AAAA1111", "prog-forced", device["device_id"], extra={"program_id": program_b["id"]})
    assert forced.status_code == 422

    scanned = _simulate(client, "AAAA1111", "prog-course", device["device_id"])
    assert scanned.status_code == 200, scanned.text
    body = scanned.json()
    assert body["result_code"] == "VERIFICATION_PENDING"
    assert body["program_name"] == "Program A"
    assert body["program_name"] != "Program B"
    assert body["school_class_code"] == "cu111"
    assert body["course_name"] == "Networks"
    assert body["room_name"] == "Lab 2"
    assert body["attendance_created"] is False
    assert attendance_count() == 0


def test_student_enrolled_only_in_another_programs_course_is_rejected(client, admin):
    department = _department(client)
    program_b = _program(client, department["id"], "Program B")
    program_a = _program(client, department["id"], "Program A")
    school_class, device = _class_with_room(client, "cu111", "Lab 2", program_id=program_a["id"])
    course_a = _course(client, "Networks A", program_id=program_a["id"], department_id=department["id"])
    course_b = _course(client, "Networks B", program_id=program_b["id"], department_id=department["id"])
    student = _person(client, "S502", department["id"], program_b["id"])
    assert _card(client, student["id"], "BBBB2222").status_code == 201
    _join(client, student["id"], school_class["id"], course_b["id"])
    _open(client, course_a["id"], school_class["id"])

    scanned = _simulate(client, "BBBB2222", "prog-other", device["device_id"])
    assert scanned.status_code == 200, scanned.text
    body = scanned.json()
    assert body["result_code"] == "STUDENT_NOT_ENROLLED"
    assert body["program_name"] == "Program A"
    assert body["attendance_created"] is False
    assert body["session_id"] is None
    assert attendance_count() == 0


def test_assigned_program_is_used_when_course_and_class_differ(client, admin):
    department = _department(client)
    program_b = _program(client, department["id"], "Program B")
    program_a = _program(client, department["id"], "Program A")
    school_class, device = _class_with_room(client, "cu111", "Lab 2", program_id=program_b["id"])
    course = _course(client, "Networks", program_id=program_a["id"], department_id=department["id"])
    student = _person(client, "S503", department["id"], program_b["id"])
    assert _card(client, student["id"], "CCCC3333").status_code == 201
    _join(client, student["id"], school_class["id"], course["id"])
    _open(client, course["id"], school_class["id"])

    scanned = _simulate(client, "CCCC3333", "prog-class-wins", device["device_id"])
    assert scanned.status_code == 200, scanned.text
    body = scanned.json()
    assert body["result_code"] == "VERIFICATION_PENDING"
    assert body["program_name"] == "Program B"
    assert body["program_name"] != "Program A"
    assert body["attendance_created"] is False
    assert body["session_id"] is not None
    assert attendance_count() == 0
    assert program_a["id"] != program_b["id"]


def test_class_program_is_kept_when_the_device_is_saved_without_a_room_name(client, admin):
    department = _department(client)
    program_b = _program(client, department["id"], "Program B")
    program = _program(client, department["id"], "Program A")
    created = post(
        client,
        "/api/v1/school-classes",
        json={"name": "Studio", "code": "st202", "program_id": program["id"]},
    )
    assert created.status_code == 201, created.text
    device = post(
        client,
        "/api/v1/devices",
        json={"device_id": "studio-reader", "name": "Studio reader", "device_type": "esp32_node", "device_mode": "simulation"},
    )
    assert device.status_code == 201, device.text
    saved = patch(
        client,
        f"/api/v1/school-classes/{created.json()['id']}",
        json={"program_id": program["id"], "device_id": device.json()["id"]},
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["program_id"] == program["id"]
    assert body["device_id"] == device.json()["id"]
    assert body["classroom_id"]
    placed = client.get(f"/api/v1/devices/{device.json()['id']}")
    assert placed.status_code == 200, placed.text
    assert placed.json()["classroom_id"] == body["classroom_id"]
    assert placed.json()["school_class_id"] == created.json()["id"]

    course = _course(client, "Studio practice")
    student = _person(client, "S507", department["id"], program["id"])
    assert _card(client, student["id"], "ABAB7777").status_code == 201
    _join(client, student["id"], created.json()["id"], course["id"])
    _open(client, course["id"], created.json()["id"])
    scanned = _simulate(client, "ABAB7777", "prog-saved", device.json()["device_id"])
    assert scanned.status_code == 200, scanned.text
    assert scanned.json()["result_code"] == "VERIFICATION_PENDING"
    assert scanned.json()["program_name"] == "Program A"
    assert scanned.json()["program_name"] != "Program B"
    assert scanned.json()["attendance_created"] is False
    assert program["id"] != program_b["id"]


def test_device_saved_from_the_class_choice_lands_in_that_room(client, admin):
    created = post(client, "/api/v1/school-classes", json={"name": "Networks", "code": "cu111"})
    assert created.status_code == 201, created.text
    assert created.json()["classroom_id"] is None
    device = post(
        client,
        "/api/v1/devices",
        json={
            "device_id": "cu111-reader",
            "name": "CU111 reader",
            "device_type": "esp32_node",
            "device_mode": "simulation",
            "school_class_id": created.json()["id"],
        },
    )
    assert device.status_code == 201, device.text
    assert device.json()["school_class_id"] == created.json()["id"]
    assert device.json()["classroom_id"]
    listed = client.get("/api/v1/school-classes", params={"q": "cu111"})
    saved = listed.json()["items"][0]
    assert saved["classroom_id"] == device.json()["classroom_id"]
    assert saved["device_id"] == device.json()["id"]
    cleared = patch(client, f"/api/v1/devices/{device.json()['id']}", json={"school_class_id": None, "clear_classroom": True})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["classroom_id"] is None
    assert cleared.json()["school_class_id"] is None


def test_class_program_is_used_when_the_course_has_none(client, admin):
    department = _department(client)
    program_b = _program(client, department["id"], "Program B")
    program_a = _program(client, department["id"], "Program A")
    school_class, device = _class_with_room(client, "st202", "Lab 2", program_id=program_a["id"])
    course = _course(client, "Studio")
    assert course["program_id"] is None
    student = _person(client, "S504", department["id"], program_b["id"])
    assert _card(client, student["id"], "DDDD4444").status_code == 201
    _join(client, student["id"], school_class["id"], course["id"])
    _open(client, course["id"], school_class["id"])

    scanned = _simulate(client, "DDDD4444", "prog-class", device["device_id"])
    assert scanned.status_code == 200, scanned.text
    assert scanned.json()["program_name"] == "Program A"
    assert scanned.json()["program_note"] is None
    assert scanned.json()["attendance_created"] is False
    assert attendance_count() == 0


def test_enrolled_student_program_is_named_when_the_session_has_none(client, admin):
    department = _department(client)
    program_b = _program(client, department["id"], "Program B")
    program_a = _program(client, department["id"], "Program A")
    school_class, device = _class_with_room(client, "cu111", "Lab 2")
    course = _course(client, "Networks")
    student = _person(client, "S505", department["id"], program_a["id"])
    assert _card(client, student["id"], "EEEE5555").status_code == 201
    image = make_tagged_png("embed:AAA")
    enrolled_face = post(
        client,
        f"/api/v1/students/{student['id']}/face/enroll",
        files={"image": ("face.png", image, "image/png")},
        data={"consent_acknowledged": "true"},
    )
    assert enrolled_face.status_code == 201, enrolled_face.text
    _join(client, student["id"], school_class["id"], course["id"])
    _open(client, course["id"], school_class["id"])

    scanned = _simulate(client, "EEEE5555", "prog-student", device["device_id"])
    assert scanned.status_code == 200, scanned.text
    assert scanned.json()["result_code"] == "VERIFICATION_PENDING"
    assert scanned.json()["program_name"] == "Program A"
    assert scanned.json()["program_name"] != "Program B"
    assert "enrolled student" in (scanned.json()["program_note"] or "").lower()
    assert attendance_count() == 0

    matched = post(
        client,
        f"/api/v1/verification/{scanned.json()['session_id']}/image",
        files={"image": ("frame.jpg", make_tagged_png("probe:AAA"), "image/jpeg")},
    )
    assert matched.status_code == 200, matched.text
    assert matched.json()["result_code"] == "FACE_VERIFIED"
    assert matched.json()["program_name"] == "Program A"
    assert matched.json()["attendance_created"] is True
    assert attendance_count() == 1

    bare = _student(client, "S506", "Grace", "Hopper")
    assert _card(client, bare["id"], "FFFF6666").status_code == 201
    _join(client, bare["id"], school_class["id"], course["id"])
    unclear = _simulate(client, "FFFF6666", "prog-none", device["device_id"])
    assert unclear.status_code == 200, unclear.text
    assert unclear.json()["result_code"] == "VERIFICATION_PENDING"
    assert "no single program" not in unclear.json()["display_message"].lower()
    assert unclear.json()["program_name"] is None
    assert unclear.json()["program_name"] != "Program B"
    assert unclear.json()["attendance_created"] is False
    assert unclear.json()["session_id"] is not None
    assert attendance_count() == 1


def test_open_class_without_a_program_accepts_an_enrolled_student(client, admin):
    """The screen the user hit: no program on the course or class, two programs exist, card in that room."""
    department = _department(client)
    program_b = _program(client, department["id"], "Program B")
    program_a = _program(client, department["id"], "Program A")
    school_class, device = _class_with_room(client, "ST103", "ST 103")
    course = _course(client, "HISTORY OF CIVILIZATION")
    assert course["program_id"] is None
    assert school_class["program_id"] is None
    student = _person(client, "112037", department["id"], program_a["id"])
    assert _card(client, student["id"], "1113").status_code == 201
    image = make_tagged_png("embed:JULES")
    face = post(
        client,
        f"/api/v1/students/{student['id']}/face/enroll",
        files={"image": ("face.png", image, "image/png")},
        data={"consent_acknowledged": "true"},
    )
    assert face.status_code == 201, face.text
    assert post(client, f"/api/v1/school-classes/{school_class['id']}/students", json={"student_id": student["id"]}).status_code == 201
    opened = _open(client, course["id"], school_class["id"])
    assert opened["program_name"] is None
    assert "no single program" not in (opened.get("program_note") or "").lower()
    held = _simulate(client, "1113", "st103-class-only", device["device_id"])
    assert held.status_code == 200, held.text
    assert held.json()["result_code"] == "STUDENT_NOT_ENROLLED"
    assert held.json()["result_code"] != "AMBIGUOUS_SESSION"
    assert "ST103" in held.json()["display_message"]
    assert "HISTORY OF CIVILIZATION" in held.json()["display_message"]
    assert held.json()["enrolled"] is False
    assert held.json()["attendance_created"] is False

    _join_course = post(
        client,
        f"/api/v1/courses/{course['id']}/enrollments",
        json={"student_id": student["id"], "school_class_id": school_class["id"]},
    )
    assert _join_course.status_code == 201, _join_course.text
    scanned = _simulate(client, "1113", "st103-enrolled", device["device_id"])
    assert scanned.status_code == 200, scanned.text
    assert scanned.json()["result_code"] == "VERIFICATION_PENDING"
    assert scanned.json()["program_name"] == "Program A"
    assert scanned.json()["program_name"] != "Program B"
    assert scanned.json()["enrolled"] is True
    assert scanned.json()["school_class_code"] == "ST103"
    assert scanned.json()["room_name"] == "ST 103"
    assert scanned.json()["attendance_created"] is False
    matched = post(
        client,
        f"/api/v1/verification/{scanned.json()['session_id']}/image",
        files={"image": ("frame.jpg", make_tagged_png("probe:JULES"), "image/jpeg")},
    )
    assert matched.status_code == 200, matched.text
    assert matched.json()["result_code"] == "FACE_VERIFIED"
    assert matched.json()["attendance_created"] is True
    assert attendance_count() == 1
    assert program_a["id"] != program_b["id"]
