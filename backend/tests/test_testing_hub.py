"""One path: manual session, RFID scan, then one image. Attendance follows the image only."""

from __future__ import annotations

from sqlalchemy import select

from app.core.config import get_settings
from app.core.result_codes import ALL_CODES
from app.db.session import get_session_factory
from app.models import AuditLog
from tests.conftest import attendance_count, patch, post
from tests.factories import open_manual_session
from tests.fakes import make_tagged_png
from tests.test_system import _card, _enroll, _student, _world


def _simulate(client, uid, event_id, device_id="classroom-node-01"):
    return post(
        client,
        "/api/v1/dev/rfid/simulate",
        json={"device_id": device_id, "event_id": event_id, "card_uid": uid},
    )


def _staff_image(client, session_id, tag):
    return post(
        client,
        f"/api/v1/verification/{session_id}/image",
        files={"image": ("frame.jpg", make_tagged_png(tag), "image/jpeg")},
    )


def test_manual_session_scan_and_camera_are_one_path(client, admin):
    room, _device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    bob = _student(client, "S200", "Bob", "Stone")
    grace = _student(client, "S300", "Grace", "Hopper")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _card(client, bob["id"], "BBBB2222").status_code == 201
    assert _card(client, grace["id"], "CCCC3333").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    assert _enroll(client, grace["id"], "embed:CCC").status_code == 201

    unknown = _simulate(client, "DDDD4444", "hub-unknown")
    assert unknown.status_code == 200, unknown.text
    assert unknown.json()["result_code"] == "STUDENT_NOT_FOUND"
    assert unknown.json()["result_code"] in ALL_CODES
    assert unknown.json()["attendance_created"] is False
    assert attendance_count() == 0

    idle = _simulate(client, "AAAA1111", "hub-idle")
    assert idle.json()["result_code"] == "NO_ACTIVE_SESSION"
    assert idle.json()["attendance_created"] is False
    assert attendance_count() == 0

    lesson = open_manual_session(client, room["id"], [grace["id"]], code="cu111")
    session = lesson["session"]
    assert session["status"] == "open"
    assert session["activation_mode"] == "manual"
    assert session["present_count"] == 0
    assert session["school_class_code"] == "cu111"
    assert session["classroom_id"] == room["id"]
    assert session["timetable_entry_id"] is None
    assert any(item["device_id"] == "classroom-node-01" for item in session["room_devices"])
    assert attendance_count() == 0

    db = get_session_factory()()
    try:
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.action == "attendance_session.manual_open",
                AuditLog.entity_id == str(session["id"]),
            )
        )
        assert audit is not None
        assert audit.details["reason"] == "Automated test session for this class"
        assert audit.details["manual_reason"] == "Automated test session for this class"
        assert audit.details["classroom_id"] == room["id"]
    finally:
        db.close()

    not_enrolled = _simulate(client, "AAAA1111", "hub-not-enrolled")
    assert not_enrolled.json()["result_code"] == "STUDENT_NOT_ENROLLED"
    assert not_enrolled.json()["attendance_created"] is False
    assert attendance_count() == 0

    second = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": lesson["course"]["id"],
            "school_class_id": lesson["school_class"]["id"],
            "classroom_id": room["id"],
            "manual_reason": "Trying to open a second session in the same room",
        },
    )
    assert second.status_code == 409, second.text

    other = post(client, "/api/v1/classrooms", json={"name": "Moved room"})
    assert other.status_code == 201, other.text
    created = post(
        client,
        "/api/v1/timetable",
        json={
            "course_id": lesson["course"]["id"],
            "school_class_id": lesson["school_class"]["id"],
            "teacher_user_id": admin["id"],
            "classroom_id": room["id"],
            "day_of_week": 0,
            "start_time": "09:00:00",
            "end_time": "09:45:00",
        },
    )
    assert created.status_code == 201, created.text
    moved = patch(client, f"/api/v1/timetable/{created.json()['id']}", json={"classroom_id": other.json()["id"]})
    assert moved.status_code == 200, moved.text

    group_id = lesson["school_class"]["id"]
    course_id = lesson["course"]["id"]
    for student_id in (ada["id"], bob["id"]):
        assert post(client, f"/api/v1/school-classes/{group_id}/students", json={"student_id": student_id}).status_code == 201
        assert post(
            client,
            f"/api/v1/courses/{course_id}/enrollments",
            json={"student_id": student_id, "school_class_id": group_id},
        ).status_code == 201

    cards = client.get("/api/v1/rfid-cards?page_size=100")
    by_uid = {item["card_uid"]: item for item in cards.json()["items"]}
    assert by_uid["AAAA1111"]["face_enrolled"] is True
    assert by_uid["BBBB2222"]["face_enrolled"] is False

    pending = _simulate(client, "AAAA1111", "hub-pending")
    assert pending.status_code == 200, pending.text
    assert pending.json()["result_code"] == "VERIFICATION_PENDING"
    assert pending.json()["attendance_created"] is False
    assert pending.json()["session_id"]
    assert attendance_count() == 0
    detail = client.get(f"/api/v1/verification/{pending.json()['session_id']}")
    assert detail.json()["student_name"] == "Ada Lovelace"
    assert detail.json()["student_id"] == ada["id"]
    assert detail.json()["school_class_code"] == "cu111"
    assert detail.json()["face_enrolled"] is True
    assert detail.json()["classroom_name"] == room["name"]

    mismatch = _staff_image(client, pending.json()["session_id"], "probe:ZZZ")
    assert mismatch.json()["result_code"] == "FACE_MISMATCH"
    assert mismatch.json()["attendance_created"] is False
    assert mismatch.json()["display_message"] == "Face mismatch"
    assert attendance_count() == 0
    compared = client.adapter.calls[-1]
    assert compared
    assert {student_id for _template_id, student_id in compared} == {ada["id"]}

    no_face = _simulate(client, "BBBB2222", "hub-no-template")
    assert no_face.json()["result_code"] == "VERIFICATION_PENDING"
    assert attendance_count() == 0
    missing = _staff_image(client, no_face.json()["session_id"], "probe:BBB")
    assert missing.json()["result_code"] == "NO_FACE_TEMPLATE"
    assert missing.json()["result_code"] in ALL_CODES
    assert missing.json()["display_message"] == "No enrolled face"
    assert missing.json()["attendance_created"] is False
    assert attendance_count() == 0

    again = _simulate(client, "AAAA1111", "hub-match")
    assert again.json()["result_code"] == "VERIFICATION_PENDING"
    assert attendance_count() == 0
    matched = _staff_image(client, again.json()["session_id"], "probe:AAA")
    assert matched.json()["result_code"] == "FACE_VERIFIED"
    assert matched.json()["attendance_created"] is True
    assert attendance_count() == 1

    duplicate = _simulate(client, "AAAA1111", "hub-duplicate")
    assert duplicate.json()["result_code"] == "ALREADY_MARKED"
    assert duplicate.json()["attendance_created"] is False
    assert attendance_count() == 1

    waiting = _simulate(client, "CCCC3333", "hub-close")
    assert waiting.json()["result_code"] == "VERIFICATION_PENDING"
    assert attendance_count() == 1
    closed = post(client, f"/api/v1/attendance-sessions/{session['id']}/close")
    assert closed.status_code == 200, closed.text
    late = _staff_image(client, waiting.json()["session_id"], "probe:CCC")
    assert late.json()["result_code"] == "SESSION_CLOSED"
    assert late.json()["attendance_created"] is False
    assert attendance_count() == 1

    settings = get_settings()
    settings.dev_rfid_simulation = False
    try:
        hidden = _simulate(client, "AAAA1111", "hub-off")
        assert hidden.status_code == 404
        assert hidden.json()["detail"] == "Set DEV_RFID_SIMULATION=true in backend/.env and restart the API."
    finally:
        settings.dev_rfid_simulation = True
    settings.environment = "production"
    try:
        hidden = _simulate(client, "AAAA1111", "hub-prod")
        assert hidden.status_code == 404
    finally:
        settings.environment = "test"


def test_class_room_opens_a_session_without_a_separate_classroom_step(client, admin):
    """The class stores the room. Opening a session does not ask for another place record."""
    created = post(
        client,
        "/api/v1/school-classes",
        json={"name": "Networks", "code": "cu 111", "room_name": "North lab"},
    )
    assert created.status_code == 201, created.text
    group = created.json()
    assert group["code"] == "cu111"
    assert group["room_name"] == "North lab"
    assert group["classroom_id"]

    device = post(
        client,
        "/api/v1/devices",
        json={"device_id": "lab-reader", "name": "Lab reader", "device_type": "esp32_node"},
    )
    assert device.status_code == 201, device.text
    assigned = patch(
        client,
        f"/api/v1/school-classes/{group['id']}",
        json={"device_id": device.json()["id"]},
    )
    assert assigned.status_code == 200, assigned.text
    placed = client.get(f"/api/v1/devices/{device.json()['id']}")
    assert placed.status_code == 200, placed.text
    assert placed.json()["classroom_id"] == group["classroom_id"]
    assert placed.json()["classroom_name"] == "North lab"

    moved = patch(client, f"/api/v1/school-classes/{group['id']}", json={"room_name": "South lab"})
    assert moved.status_code == 200, moved.text
    assert moved.json()["room_name"] == "South lab"
    followed = client.get(f"/api/v1/devices/{device.json()['id']}")
    assert followed.json()["classroom_id"] == moved.json()["classroom_id"]
    assert followed.json()["classroom_name"] == "South lab"

    reused = post(
        client,
        "/api/v1/school-classes",
        json={"name": "Studio", "code": "st202", "room_name": "South lab"},
    )
    assert reused.status_code == 201, reused.text
    assert reused.json()["classroom_id"] == moved.json()["classroom_id"]
    assert reused.json()["room_name"] == "South lab"

    course = post(client, "/api/v1/courses", json={"name": "Computer Networks"})
    assert course.status_code == 201, course.text
    bare = post(client, "/api/v1/school-classes", json={"name": "Empty place", "code": "st 101"})
    assert bare.status_code == 201, bare.text
    assert bare.json()["code"] == "st101"
    assert bare.json()["room_name"] is None
    missing_room = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": course.json()["id"],
            "school_class_id": bare.json()["id"],
            "manual_reason": "No room on this class yet",
        },
    )
    assert missing_room.status_code == 422, missing_room.text
    assert "room name" in missing_room.json()["detail"].lower()

    student = _student(client, "S401", "Ada", "Lovelace")
    assert _card(client, student["id"], "DDDD4444").status_code == 201
    assert post(client, f"/api/v1/school-classes/{group['id']}/students", json={"student_id": student["id"]}).status_code == 201
    assert post(
        client,
        f"/api/v1/courses/{course.json()['id']}/enrollments",
        json={"student_id": student["id"], "school_class_id": group["id"]},
    ).status_code == 201
    assert _enroll(client, student["id"], "embed:AAA").status_code == 201

    opened = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group["id"],
            "manual_reason": "Camera test for this class",
        },
    )
    assert opened.status_code == 200, opened.text
    session = opened.json()
    assert session["school_class_code"] == "cu111"
    assert session["classroom_name"] == "South lab"
    assert session["present_count"] == 0
    assert any(item["device_id"] == "lab-reader" for item in session["room_devices"])
    assert attendance_count() == 0

    pending = _simulate(client, "DDDD4444", "class-room-scan", device_id="lab-reader")
    assert pending.status_code == 200, pending.text
    assert pending.json()["result_code"] == "VERIFICATION_PENDING"
    assert pending.json()["attendance_created"] is False
    assert attendance_count() == 0

    mismatch = _staff_image(client, pending.json()["session_id"], "probe:ZZZ")
    assert mismatch.status_code == 200, mismatch.text
    assert mismatch.json()["result_code"] == "FACE_MISMATCH"
    assert mismatch.json()["attendance_created"] is False
    assert attendance_count() == 0
