"""Physical scan log, attendance source filter, and device readiness."""

from __future__ import annotations

from tests.conftest import post
from tests.factories import open_manual_session
from tests.test_system import _card, _enroll, _image, _scan, _student, _world


def test_physical_log_names_known_cards_and_shows_unknown(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]], code="cu111")

    unknown = _scan(client, device["api_key"], "BBBB2222", "evt-unknown")
    assert unknown.json()["result_code"] == "STUDENT_NOT_FOUND"
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-known")
    assert _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA").json()["result_code"] == "FACE_VERIFIED"

    log = client.get("/api/v1/physical/scans").json()
    assert log["total"] == 2
    newest, oldest = log["items"]
    assert newest["known"] is True and newest["student_name"] == "Ada Lovelace" and newest["student_number"] == "S100"
    assert newest["card_uid"] == "AAAA1111"
    assert newest["result_code"] == "FACE_VERIFIED" and newest["attendance_created"] is True and newest["photo_received"] is True
    assert newest["source"] == "physical" and newest["device_id"] == "classroom-node-01"
    assert oldest["known"] is False and oldest["student_name"] is None and oldest["card_uid"] == "BBBB2222"
    assert oldest["result_code"] == "STUDENT_NOT_FOUND"

    assert [i["card_uid"] for i in client.get("/api/v1/physical/scans?known=unknown").json()["items"]] == ["BBBB2222"]
    assert [i["card_uid"] for i in client.get("/api/v1/physical/scans?known=known").json()["items"]] == ["AAAA1111"]
    assert client.get("/api/v1/physical/scans?device_id=nope").json()["total"] == 0
    assert "api_key" not in client.get("/api/v1/physical/scans").text

    summary = client.get("/api/v1/physical/summary").json()
    assert summary["scans"] == 2 and summary["known"] == 1 and summary["unknown"] == 1 and summary["attendance_marked"] == 1


def test_attendance_has_a_source_and_a_source_filter(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]], code="cu111")
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-1")
    assert _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA").json()["attendance_created"] is True

    everything = client.get("/api/v1/attendance").json()
    assert everything["total"] == 1 and everything["items"][0]["source"] == "physical"
    assert client.get("/api/v1/attendance?source=physical").json()["total"] == 1
    assert client.get("/api/v1/attendance?source=simulation").json()["total"] == 0
    assert client.get("/api/v1/attendance?source=manual").json()["total"] == 0
    assert client.get("/api/v1/attendance?source=bogus").status_code == 422


def test_readiness_tells_whether_board_and_camera_are_ready(client, admin):
    room, device = _world(client)
    first = client.get("/api/v1/physical/readiness").json()["devices"]
    assert len(first) == 1 and first[0]["device_id"] == "classroom-node-01"
    assert first[0]["ready_to_communicate"] is False and first[0]["camera_proven"] is False
    states = {c["key"]: c["state"] for c in first[0]["checks"]}
    assert states["board"] == "fail" and states["camera"] == "unknown" and states["lesson"] == "warn"

    beat = client.post("/api/v1/device/heartbeat", headers={"X-Device-Key": device["api_key"]})
    assert beat.status_code == 200
    second = client.get("/api/v1/physical/readiness").json()["devices"][0]
    states = {c["key"]: c["state"] for c in second["checks"]}
    assert states["board"] == "ok" and second["ready_to_communicate"] is True
    assert second["ready_for_attendance"] is False

    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]], code="cu111")
    third = client.get("/api/v1/physical/readiness").json()["devices"][0]
    assert third["ready_for_attendance"] is True and third["camera_proven"] is False
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-ready")
    _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA")
    fourth = client.get("/api/v1/physical/readiness").json()["devices"][0]
    assert fourth["camera_proven"] is True
    assert "api_key" not in client.get("/api/v1/physical/readiness").text


def test_lesson_monitor_lists_enrolled_students_who_are_not_marked(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    grace = _student(client, "S200", "Grace", "Hopper")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    lesson = open_manual_session(client, room["id"], [ada["id"], grace["id"]], code="cu111")
    sid = lesson["session"]["id"]

    before = client.get(f"/api/v1/attendance-sessions/{sid}/activity").json()["roster"]
    assert before["expected"] == 2 and before["marked"] == 0
    assert [m["student_number"] for m in before["not_marked"]] == ["S100", "S200"]
    ada_row, grace_row = before["not_marked"]
    assert ada_row["has_card"] is True and ada_row["has_face"] is True
    assert grace_row["has_card"] is False and grace_row["has_face"] is False

    pending = _scan(client, device["api_key"], "AAAA1111", "evt-roster")
    assert _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA").json()["attendance_created"] is True
    after = client.get(f"/api/v1/attendance-sessions/{sid}/activity").json()["roster"]
    assert after["marked"] == 1 and [m["student_number"] for m in after["not_marked"]] == ["S200"]
