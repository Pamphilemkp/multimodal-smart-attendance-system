"""Device responses, modes, idempotency, and limits. One attendance path."""

from __future__ import annotations

from app.core.config import get_settings
from app.core.rate_limit import device_rate_limiter
from tests.conftest import attendance_count, post
from tests.factories import open_manual_session
from tests.test_system import _card, _enroll, _image, _scan, _student, _world


def test_scan_response_names_the_student_class_course_and_room(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    assert client.get(f"/api/v1/devices/{device['id']}").json()["device_mode"] == "physical"
    assert client.get(f"/api/v1/devices/{device['id']}").json()["online"] is False
    assert client.get(f"/api/v1/devices/{device['id']}").json()["link_state"] == "offline"
    assert client.get(f"/api/v1/devices/{device['id']}").json()["last_seen_at"] is None

    lesson = open_manual_session(client, room["id"], [ada["id"]], code="cu111")
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-contract")
    body = pending.json()
    assert pending.status_code == 200, pending.text
    assert body["result_code"] == "VERIFICATION_PENDING"
    assert body["state"] == "pending"
    assert body["session_id"]
    assert body["student_name"] == "Ada Lovelace"
    assert body["student_number"] == "S100"
    assert body["enrolled"] is True
    assert body["school_class_code"] == "cu111"
    assert body["course_name"] == "Mathematics"
    assert body["room_name"] == room["name"]
    assert body["face_verification_required"] is True
    assert body["image_required"] is True
    assert body["attendance_created"] is False
    assert body["scanned_at"]
    assert "embedding" not in pending.text
    assert "api_key" not in pending.text
    assert attendance_count() == 0

    seen = client.get(f"/api/v1/devices/{device['id']}").json()
    assert seen["last_seen_at"]
    assert seen["online"] is True
    assert seen["link_state"] == "online"

    poll = client.get(f"/api/v1/device/sessions/{body['session_id']}", headers={"X-Device-Key": device["api_key"]})
    assert poll.status_code == 200, poll.text
    assert poll.json()["state"] == "pending"
    assert poll.json()["expires_at"]
    assert poll.json()["image_required"] is True
    assert poll.json()["result_code"] == "VERIFICATION_PENDING"
    assert poll.json()["attendance_created"] is False

    verified = _image(client, device["api_key"], body["session_id"], "probe:AAA")
    assert verified.json()["result_code"] == "FACE_VERIFIED"
    assert verified.json()["attendance_created"] is True
    assert verified.json()["image_required"] is False
    assert verified.json()["face_verification_required"] is False
    assert attendance_count() == 1

    replay = _scan(client, device["api_key"], "AAAA1111", "evt-contract")
    assert replay.json()["result_code"] == "VERIFICATION_PENDING"
    assert replay.json()["attendance_created"] is False
    assert attendance_count() == 1

    again = _scan(client, device["api_key"], "AAAA1111", "evt-contract-2")
    assert again.json()["result_code"] == "ALREADY_MARKED"
    assert again.json()["attendance_created"] is False
    assert again.json()["enrolled"] is True
    assert attendance_count() == 1

    after = client.get(
        f"/api/v1/device/sessions/{body['session_id']}",
        headers={"X-Device-Key": device["api_key"]},
    )
    assert after.json()["image_required"] is False
    assert after.json()["attendance_created"] is True
    assert lesson["session"]["id"]


def test_unknown_inactive_and_not_enrolled_stay_auditable(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    unknown = _scan(client, device["api_key"], "DEADBEEF", "evt-unknown-contract")
    assert unknown.json()["result_code"] == "STUDENT_NOT_FOUND"
    assert unknown.json()["student_name"] is None
    assert unknown.json()["enrolled"] is None
    assert unknown.json()["attendance_created"] is False
    assert unknown.json()["session_id"] is None

    assert post(client, f"/api/v1/students/{ada['id']}/deactivate").status_code == 200
    inactive = _scan(client, device["api_key"], "AAAA1111", "evt-inactive-student")
    assert inactive.json()["result_code"] == "STUDENT_NOT_FOUND"
    assert inactive.json()["attendance_created"] is False
    assert attendance_count() == 0

    events = client.get(f"/api/v1/devices/{device['id']}/events")
    assert events.status_code == 200
    assert events.json()[0]["created_at_local"]
    assert "api_key" not in events.text
    assert room["id"]


def test_simulation_scan_does_not_mark_a_device_online(client, admin):
    _room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    simulated = post(
        client,
        "/api/v1/dev/rfid/simulate",
        json={"device_id": device["device_id"], "event_id": "hub-seen", "card_uid": "AAAA1111"},
    )
    assert simulated.status_code == 200, simulated.text
    fetched = client.get(f"/api/v1/devices/{device['id']}").json()
    assert fetched["last_seen_at"] is None
    assert fetched["online"] is False
    assert "api_key" not in simulated.text

    created = post(
        client,
        "/api/v1/devices",
        json={
            "device_id": "laptop-hub",
            "name": "Laptop hub",
            "classroom_id": device["classroom_id"],
            "device_type": "laptop",
            "device_mode": "simulation",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["device_mode"] == "simulation"
    assert created.json()["link_state"] == "simulation"
    assert created.json()["online"] is False
    called = client.post(
        "/api/v1/device/rfid/scans",
        json={"device_id": "laptop-hub", "event_id": "evt-sim-key", "card_uid": "AAAA1111"},
        headers={"X-Device-Key": created.json()["api_key"]},
    )
    assert called.status_code == 200, called.text
    after = client.get(f"/api/v1/devices/{created.json()['id']}").json()
    assert after["last_seen_at"]
    assert after["online"] is False
    assert after["link_state"] == "simulation"
    assert after["device_mode"] == "simulation"


def test_metadata_camera_url_is_rejected_before_fetch(client, admin):
    denied = post(
        client,
        "/api/v1/devices",
        json={
            "device_id": "bad-cam",
            "name": "Bad camera",
            "device_type": "esp32_node",
            "camera_capture_url": "http://169.254.169.254/latest/meta-data",
        },
    )
    assert denied.status_code == 422


def test_device_scan_rate_limit(client, admin):
    _room, device = _world(client)
    settings = get_settings()
    settings.device_scan_rate_limit_attempts = 2
    device_rate_limiter.reset()
    try:
        first = _scan(client, device["api_key"], "DEADBEEF", "evt-rate-1")
        second = _scan(client, device["api_key"], "DEADBEEF", "evt-rate-2")
        third = _scan(client, device["api_key"], "DEADBEEF", "evt-rate-3")
        assert first.status_code == 200
        assert second.status_code == 200
        assert third.status_code == 429
        assert third.headers.get("retry-after")
    finally:
        settings.device_scan_rate_limit_attempts = 1000
        device_rate_limiter.reset()
