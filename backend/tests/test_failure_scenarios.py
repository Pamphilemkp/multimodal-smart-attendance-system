"""Named device outcomes. A failed check must not create attendance."""

from __future__ import annotations

from datetime import timedelta

from app.core.result_codes import ALL_CODES
from app.core.timeutil import utcnow
from app.db.session import get_session_factory
from app.models import VerificationSession
from tests.conftest import attendance_count, delete, patch, post
from tests.factories import open_manual_session
from tests.fakes import make_tagged_png
from tests.test_system import _card, _enroll, _image, _scan, _student, _world


def _assert_failure(response, code: str):
    body = response.json()
    assert response.status_code == 200, response.text
    assert body["result_code"] == code
    assert code in ALL_CODES
    assert body["display_message"]
    assert body["attendance_created"] is False
    assert attendance_count() == 0


def test_audit_api_returns_raw_action_keys(client, admin):
    logs = client.get("/api/v1/audit-logs?page_size=20")
    actions = [item["action"] for item in logs.json()["items"]]
    assert "auth.login" in actions
    summary = client.get("/api/v1/dashboard/summary")
    recent = [item["action"] for item in summary.json()["recent_activity"]]
    assert "auth.login" in recent
    assert "Signed In" not in recent


def test_named_failure_and_success_outcomes(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    grace = _student(client, "S200", "Grace", "Hopper")

    unknown = _scan(client, device["api_key"], "BBBBBBBB", "evt-unknown")
    _assert_failure(unknown, "STUDENT_NOT_FOUND")
    assert unknown.json()["scanned_at"]

    assigned = _card(client, ada["id"], "AAAA1111")
    assert assigned.status_code == 201
    assert post(client, f"/api/v1/rfid-cards/{assigned.json()['id']}/deactivate").status_code == 200
    inactive = _scan(client, device["api_key"], "AAAA1111", "evt-inactive")
    _assert_failure(inactive, "STUDENT_NOT_FOUND")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201

    idle = _scan(client, device["api_key"], "AAAA1111", "evt-idle")
    _assert_failure(idle, "NO_ACTIVE_SESSION")

    group = post(client, "/api/v1/school-classes", json={"name": "Year 10", "code": "Y10"})
    other_course = post(client, "/api/v1/courses", json={"name": "Science", "code": "SCI"})
    assert post(client, f"/api/v1/school-classes/{group.json()['id']}/students", json={"student_id": ada["id"]}).status_code == 201
    opened = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": other_course.json()["id"],
            "school_class_id": group.json()["id"],
            "classroom_id": room["id"],
            "start_time": "08:00:00",
            "end_time": "08:45:00",
            "manual_reason": "Session for a course the card holder has not joined",
        },
    )
    assert opened.status_code == 200, opened.text
    not_enrolled = _scan(client, device["api_key"], "AAAA1111", "evt-not-enrolled")
    _assert_failure(not_enrolled, "STUDENT_NOT_ENROLLED")
    assert post(client, f"/api/v1/attendance-sessions/{opened.json()['id']}/close").status_code == 200
    closed = _scan(client, device["api_key"], "AAAA1111", "evt-closed-room")
    _assert_failure(closed, "SESSION_CLOSED")

    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    assert _card(client, grace["id"], "BBBB2222").status_code == 201
    assert _enroll(client, grace["id"], "embed:BBB").status_code == 201
    lesson = open_manual_session(client, room["id"], [ada["id"], grace["id"]], code="Y11")

    other = post(client, "/api/v1/classrooms", json={"name": "Lab 2", "code": "LAB-2"})
    pending_room = _scan(client, device["api_key"], "AAAA1111", "evt-wrong-room")
    assert pending_room.json()["result_code"] == "VERIFICATION_PENDING"
    assert pending_room.json()["scanned_at"]
    moved = patch(client, f"/api/v1/devices/{device['id']}", json={"classroom_id": other.json()["id"]})
    assert moved.status_code == 200
    mismatch_room = _image(client, device["api_key"], pending_room.json()["session_id"], "probe:AAA")
    _assert_failure(mismatch_room, "CLASSROOM_MISMATCH")
    assert patch(client, f"/api/v1/devices/{device['id']}", json={"classroom_id": room["id"]}).status_code == 200

    pending_expire = _scan(client, device["api_key"], "AAAA1111", "evt-expire")
    db = get_session_factory()()
    try:
        row = db.get(VerificationSession, pending_expire.json()["session_id"])
        row.expires_at = utcnow() - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()
    expired = _image(client, device["api_key"], pending_expire.json()["session_id"], "probe:AAA")
    _assert_failure(expired, "SESSION_EXPIRED")

    pending_gif = _scan(client, device["api_key"], "AAAA1111", "evt-gif")
    unsupported = client.post(
        f"/api/v1/device/sessions/{pending_gif.json()['session_id']}/image",
        files={"image": ("frame.gif", b"GIF89a-not-an-image", "image/gif")},
        headers={"X-Device-Key": device["api_key"]},
    )
    _assert_failure(unsupported, "CAMERA_ERROR")

    pending_bad = _scan(client, device["api_key"], "AAAA1111", "evt-corrupt")
    corrupt = client.post(
        f"/api/v1/device/sessions/{pending_bad.json()['session_id']}/image",
        files={"image": ("frame.png", b"this is not an image", "image/png")},
        headers={"X-Device-Key": device["api_key"]},
    )
    _assert_failure(corrupt, "CAMERA_ERROR")
    assert corrupt.json()["display_message"] == "Invalid image"

    no_face = _image(client, device["api_key"], _scan(client, device["api_key"], "AAAA1111", "evt-noface").json()["session_id"], "noface")
    _assert_failure(no_face, "NO_FACE_DETECTED")
    multi = _image(client, device["api_key"], _scan(client, device["api_key"], "AAAA1111", "evt-multi").json()["session_id"], "multi")
    _assert_failure(multi, "MULTIPLE_FACES_DETECTED")
    mismatch = _image(client, device["api_key"], _scan(client, device["api_key"], "AAAA1111", "evt-mismatch").json()["session_id"], "probe:BBB")
    _assert_failure(mismatch, "FACE_MISMATCH")

    pending_ok = _scan(client, device["api_key"], "AAAA1111", "evt-ok")
    verified = _image(client, device["api_key"], pending_ok.json()["session_id"], "probe:AAA")
    assert verified.status_code == 200, verified.text
    assert verified.json()["result_code"] == "FACE_VERIFIED"
    assert verified.json()["attendance_created"] is True
    assert verified.json()["scanned_at"]
    assert attendance_count() == 1

    duplicate = _scan(client, device["api_key"], "AAAA1111", "evt-duplicate")
    assert duplicate.json()["result_code"] == "ALREADY_MARKED"
    assert duplicate.json()["attendance_created"] is False
    assert attendance_count() == 1

    pending_grace = _scan(client, device["api_key"], "BBBB2222", "evt-grace")
    assert pending_grace.json()["result_code"] == "VERIFICATION_PENDING"
    assert attendance_count() == 1
    closed_pending = post(client, f"/api/v1/attendance-sessions/{lesson['session']['id']}/close")
    assert closed_pending.status_code == 200
    late_image = client.post(
        f"/api/v1/device/sessions/{pending_grace.json()['session_id']}/image",
        files={"image": ("frame.png", make_tagged_png("probe:BBB"), "image/png")},
        headers={"X-Device-Key": device["api_key"]},
    )
    assert late_image.json()["result_code"] == "SESSION_CLOSED"
    assert late_image.json()["attendance_created"] is False
    assert attendance_count() == 1
