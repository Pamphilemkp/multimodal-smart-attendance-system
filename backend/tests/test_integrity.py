"""Database-level rules, enrollment transfer, the simulator's use of the device routes, and real concurrency.

Recognition here is the scripted test adapter. These tests prove business rules and
transaction safety. They do not prove that the real face recognizer is accurate.
"""

from __future__ import annotations

import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
import uvicorn
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.timeutil import utcnow
from app.db.session import get_session_factory
from app.models import (
    AttendanceRecord,
    DeviceEvent,
    DeviceNode,
    Enrollment,
    RFIDCard,
    Student,
    VerificationSession,
)
from tests.conftest import attendance_count, csrf_headers, patch, post
from tests.factories import open_manual_session
from tests.fakes import make_tagged_png
from tests.test_system import _card, _enroll, _image, _scan, _student, _world


def _session():
    return get_session_factory()()


# ---------------------------------------------------------------- students


def test_student_email_is_unique_ignoring_case(client, admin):
    first = post(client, "/api/v1/students", json={"student_number": "E1", "first_name": "A", "last_name": "One", "class_name": "X", "email": "Same@Example.com"})
    assert first.status_code == 201, first.text
    assert first.json()["email"] == "same@example.com"
    clash = post(client, "/api/v1/students", json={"student_number": "E2", "first_name": "B", "last_name": "Two", "class_name": "X", "email": "SAME@example.com"})
    assert clash.status_code == 409
    assert "email" in clash.json()["detail"].lower()
    second = post(client, "/api/v1/students", json={"student_number": "E2", "first_name": "B", "last_name": "Two", "class_name": "X", "email": "other@example.com"})
    assert second.status_code == 201
    renamed = patch(client, f"/api/v1/students/{second.json()['id']}", json={"email": "same@example.com"})
    assert renamed.status_code == 409
    own = patch(client, f"/api/v1/students/{first.json()['id']}", json={"email": "Same@example.com", "first_name": "Alpha"})
    assert own.status_code == 200, own.text
    assert own.json()["first_name"] == "Alpha"
    # Editing updates the original row. No second row appears.
    assert client.get("/api/v1/students").json()["total"] == 2
    # Two students without an email are allowed.
    for number in ("N1", "N2"):
        assert post(client, "/api/v1/students", json={"student_number": number, "first_name": "No", "last_name": "Mail", "class_name": "X"}).status_code == 201


def test_database_rejects_duplicate_email_and_student_number(client, admin):
    _student(client, "D1", "A", "A")
    db = _session()
    try:
        now = utcnow()
        db.add(Student(student_number="D1", first_name="x", last_name="y", class_name="c", created_at=now, updated_at=now))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        db.add(Student(student_number="D2", first_name="x", last_name="y", class_name="c", email="Mixed@Example.com", created_at=now, updated_at=now))
        db.flush()
        db.add(Student(student_number="D3", first_name="x", last_name="y", class_name="c", email="mixed@example.com", created_at=now, updated_at=now))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()


# ---------------------------------------------------------------- cards


def test_one_active_card_per_student_and_replacement_keeps_history(client, admin):
    ada = _student(client, "C1", "Ada", "L")
    first = _card(client, ada["id"], "AAAA0001")
    assert first.status_code == 201
    second = _card(client, ada["id"], "AAAA0002")
    assert second.status_code == 409, "a second active card needs an explicit replacement"
    replaced = _card(client, ada["id"], "AAAA0002", replace=True)
    assert replaced.status_code == 201, replaced.text
    cards = client.get("/api/v1/rfid-cards", params={"student_id": ada["id"]}).json()["items"]
    assert sorted((item["card_uid"], item["is_active"]) for item in cards) == [("AAAA0001", False), ("AAAA0002", True)]
    db = _session()
    try:
        db.add(RFIDCard(student_id=ada["id"], card_uid="AAAA0003", is_active=True, assigned_at=utcnow()))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()


# ---------------------------------------------------------------- enrollment


def _class_and_course(client, class_code, course_code):
    group = post(client, "/api/v1/school-classes", json={"name": f"Group {class_code}", "code": class_code})
    course_id = None
    existing = client.get("/api/v1/courses", params={"q": course_code}).json()["items"]
    if existing:
        course_id = existing[0]["id"]
    else:
        course_id = post(client, "/api/v1/courses", json={"name": f"Course {course_code}", "code": course_code}).json()["id"]
    return group.json(), course_id


def test_enrollment_duplicates_and_section_transfer(client, admin):
    ada = _student(client, "T1", "Ada", "L")
    grace = _student(client, "T2", "Grace", "H")
    class_a, course_id = _class_and_course(client, "SEC-A", "MATH")
    class_b, _ = _class_and_course(client, "SEC-B", "MATH")
    for student in (ada, grace):
        assert post(client, f"/api/v1/school-classes/{class_a['id']}/students", json={"student_id": student["id"]}).status_code == 201
    enrolled = post(client, f"/api/v1/courses/{course_id}/enrollments", json={"student_id": ada["id"], "school_class_id": class_a["id"]})
    assert enrolled.status_code == 201
    # Many students may share a class and course.
    assert post(client, f"/api/v1/courses/{course_id}/enrollments", json={"student_id": grace["id"], "school_class_id": class_a["id"]}).status_code == 201
    # Repeating the same enrollment is idempotent and creates no second row.
    again = post(client, f"/api/v1/courses/{course_id}/enrollments", json={"student_id": ada["id"], "school_class_id": class_a["id"]})
    assert again.status_code == 201
    assert again.json()["id"] == enrolled.json()["id"]
    # Enrolling the same course in a second class without a transfer is refused.
    assert post(client, f"/api/v1/school-classes/{class_b['id']}/students", json={"student_id": ada["id"]}).status_code == 201
    blocked = post(client, f"/api/v1/courses/{course_id}/enrollments", json={"student_id": ada["id"], "school_class_id": class_b["id"]})
    assert blocked.status_code == 409
    assert "transfer" in blocked.json()["detail"].lower()

    # Different course, same student: allowed.
    other_course = post(client, "/api/v1/courses", json={"name": "Physics", "code": "PHYS"}).json()["id"]
    assert post(client, f"/api/v1/courses/{other_course}/enrollments", json={"student_id": ada["id"], "school_class_id": class_b["id"]}).status_code == 201

    moved = post(client, f"/api/v1/enrollments/{enrolled.json()['id']}/transfer", json={"school_class_id": class_b["id"]})
    assert moved.status_code == 200 or moved.status_code == 201, moved.text
    assert moved.json()["school_class_id"] == class_b["id"]
    history = client.get("/api/v1/enrollments", params={"student_id": ada["id"], "course_id": course_id, "active_only": "false"}).json()
    states = sorted((row["school_class_id"], row["is_active"]) for row in history)
    assert states == sorted([(class_a["id"], False), (class_b["id"], True)])
    # Transferring to the class the student is already in, or a missing class, is rejected.
    assert post(client, f"/api/v1/enrollments/{moved.json()['id']}/transfer", json={"school_class_id": class_b["id"]}).status_code == 409
    assert post(client, f"/api/v1/enrollments/{moved.json()['id']}/transfer", json={"school_class_id": 99999}).status_code in (404, 409)
    # The ended enrollment cannot be transferred.
    assert post(client, f"/api/v1/enrollments/{enrolled.json()['id']}/transfer", json={"school_class_id": class_a["id"]}).status_code == 409


def test_database_rejects_second_active_enrollment(client, admin):
    ada = _student(client, "DB1", "Ada", "L")
    group, course_id = _class_and_course(client, "DBSEC", "DBC")
    other, _ = _class_and_course(client, "DBSEC2", "DBC")
    assert post(client, f"/api/v1/school-classes/{group['id']}/students", json={"student_id": ada["id"]}).status_code == 201
    assert post(client, f"/api/v1/courses/{course_id}/enrollments", json={"student_id": ada["id"], "school_class_id": group["id"]}).status_code == 201
    db = _session()
    try:
        db.add(Enrollment(student_id=ada["id"], course_id=course_id, school_class_id=other["id"], is_active=True, enrolled_at=utcnow()))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        # An ended row is allowed: history is kept.
        db.add(Enrollment(student_id=ada["id"], course_id=course_id, school_class_id=other["id"], is_active=False, enrolled_at=utcnow()))
        db.flush()
        db.rollback()
    finally:
        db.close()


def test_database_rejects_duplicate_attendance_for_one_session(client, admin):
    room, device = _world(client)
    ada = _student(client, "A1", "Ada", "L")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    world = open_manual_session(client, room["id"], [ada["id"]])
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-1").json()
    assert _image(client, device["api_key"], pending["session_id"], "probe:AAA").json()["attendance_created"] is True
    db = _session()
    try:
        existing = db.scalar(select(AttendanceRecord))
        now = utcnow()
        db.add(
            AttendanceRecord(
                student_id=existing.student_id,
                classroom_id=existing.classroom_id,
                attendance_session_id=existing.attendance_session_id,
                attendance_date=existing.attendance_date,
                attendance_time=now,
                period_key="session:other",
                status="present",
                verification_method="rfid_face",
                created_at=now,
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()
    assert world["session"]["status"] == "open"
    assert attendance_count() == 1


def test_foreign_keys_are_enforced(client, admin):
    db = _session()
    try:
        if db.get_bind().dialect.name == "sqlite":
            assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1  # PostgreSQL always enforces them
        db.add(RFIDCard(student_id=987654, card_uid="FFFF0001", is_active=False, assigned_at=utcnow()))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()


def test_history_survives_student_deactivation_and_card_replacement(client, admin):
    room, device = _world(client)
    ada = _student(client, "H1", "Ada", "L")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-h1").json()
    assert _image(client, device["api_key"], pending["session_id"], "probe:AAA").json()["attendance_created"] is True
    assert _card(client, ada["id"], "BBBB2222", replace=True).status_code == 201
    assert post(client, f"/api/v1/students/{ada['id']}/deactivate").status_code == 200
    history = client.get(f"/api/v1/attendance/reports/students/{ada["id"]}")
    assert history.status_code == 200
    assert history.json()["total"] == 1
    # The old card is revoked: scanning it must not start a verification.
    assert _scan(client, device["api_key"], "AAAA1111", "evt-h2").json()["result_code"] == "STUDENT_NOT_FOUND"
    assert attendance_count() == 1


# ---------------------------------------------------------------- simulator uses the device routes


def _simulation_device(client, mode="simulation", device_id="sim-node-01"):
    room = post(client, "/api/v1/classrooms", json={"name": "Sim Room", "code": "sim-room"})
    assert room.status_code == 201, room.text
    created = post(
        client,
        "/api/v1/devices",
        json={"device_id": device_id, "name": "Laptop", "classroom_id": room.json()["id"], "device_type": "laptop_sim", "device_mode": mode},
    )
    assert created.status_code == 201, created.text
    return room.json(), created.json()


def _sim_headers(client, device_id="sim-node-01"):
    return {**csrf_headers(client), "X-Simulated-Device": device_id}


def test_simulator_drives_the_real_device_routes_for_simulation_devices_only(client, admin):
    room, device = _simulation_device(client)
    ada = _student(client, "SM1", "Ada", "L")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    headers = _sim_headers(client)
    scan = client.post("/api/v1/device/rfid/scans", json={"device_id": "sim-node-01", "event_id": "sim-1", "card_uid": "AAAA1111"}, headers=headers)
    assert scan.status_code == 200, scan.text
    assert scan.json()["result_code"] == "VERIFICATION_PENDING"
    polled = client.get(f"/api/v1/device/sessions/{scan.json()['session_id']}", headers=headers)
    assert polled.json()["state"] == "pending"
    wrong = client.post(
        f"/api/v1/device/sessions/{scan.json()['session_id']}/image",
        files={"image": ("f.png", make_tagged_png("probe:ZZZ"), "image/png")},
        headers=headers,
    )
    assert wrong.json()["result_code"] == "FACE_MISMATCH"
    assert attendance_count() == 0
    second = client.post("/api/v1/device/rfid/scans", json={"device_id": "sim-node-01", "event_id": "sim-2", "card_uid": "AAAA1111"}, headers=headers).json()
    done = client.post(
        f"/api/v1/device/sessions/{second['session_id']}/image",
        files={"image": ("f.png", make_tagged_png("probe:AAA"), "image/png")},
        headers=headers,
    )
    assert done.json()["result_code"] == "FACE_VERIFIED"
    assert done.json()["attendance_created"] is True
    assert attendance_count() == 1
    # A simulation must never look like a connected terminal.
    detail = client.get(f"/api/v1/devices/{device['id']}").json()
    assert detail["last_seen_at"] is None
    assert detail["last_heartbeat_at"] is None
    assert detail["online"] is False
    assert detail["link_state"] == "simulation"
    db = _session()
    try:
        kinds = {row.event_type for row in db.scalars(select(DeviceEvent))}
    finally:
        db.close()
    assert kinds == {"rfid_simulation"}
    heartbeat = client.post("/api/v1/device/heartbeat", headers=headers)
    assert heartbeat.json()["recorded"] is False
    assert client.get(f"/api/v1/devices/{device['id']}").json()["last_heartbeat_at"] is None


def test_simulated_access_is_refused_for_physical_devices_and_unsafe_callers(client, admin):
    room, physical = _simulation_device(client, mode="physical", device_id="real-node-01")
    body = {"device_id": "real-node-01", "event_id": "x1", "card_uid": "AAAA1111"}
    assert client.post("/api/v1/device/rfid/scans", json=body, headers=_sim_headers(client, "real-node-01")).status_code == 403
    # Without a CSRF token an unsafe call is refused even for a simulation device.
    patch(client, f"/api/v1/devices/{physical['id']}", json={"device_mode": "simulation"})
    assert client.post("/api/v1/device/rfid/scans", json=body, headers={"X-Simulated-Device": "real-node-01"}).status_code == 403
    assert client.post("/api/v1/device/rfid/scans", json=body, headers=_sim_headers(client, "real-node-01")).status_code == 200
    # Unknown device and deactivated device.
    assert client.post("/api/v1/device/rfid/scans", json={**body, "device_id": "nope"}, headers=_sim_headers(client, "nope")).status_code == 401
    post(client, f"/api/v1/devices/{physical['id']}/deactivate")
    assert client.post("/api/v1/device/rfid/scans", json=body, headers=_sim_headers(client, "real-node-01")).status_code == 401
    # A signed-out caller and a lecturer cannot use the header.
    client.post("/api/v1/auth/logout", headers=csrf_headers(client))
    assert client.post("/api/v1/device/rfid/scans", json=body, headers={"X-Simulated-Device": "real-node-01"}).status_code == 401


def test_simulated_access_is_off_when_simulation_is_disabled(client, admin):
    _room, _device = _simulation_device(client)
    settings = get_settings()
    settings.dev_rfid_simulation = False
    try:
        body = {"device_id": "sim-node-01", "event_id": "x", "card_uid": "AAAA1111"}
        assert client.post("/api/v1/device/rfid/scans", json=body, headers=_sim_headers(client)).status_code == 404
    finally:
        settings.dev_rfid_simulation = True


def test_production_never_allows_simulated_access(client, admin):
    _room, _device = _simulation_device(client)
    settings = get_settings()
    settings.environment = "production"
    try:
        assert settings.simulation_enabled is False
        body = {"device_id": "sim-node-01", "event_id": "x", "card_uid": "AAAA1111"}
        assert client.post("/api/v1/device/rfid/scans", json=body, headers=_sim_headers(client)).status_code == 404
        assert client.post("/api/v1/dev/rfid/simulate", json=body, headers=csrf_headers(client)).status_code == 404
    finally:
        settings.environment = "test"


def test_physical_heartbeat_is_recorded_and_distinct_from_other_calls(client, admin):
    room, device = _world(client)
    before = client.get(f"/api/v1/devices/{device['id']}").json()
    assert before["last_heartbeat_at"] is None and before["link_state"] == "offline"
    ok = client.post("/api/v1/device/heartbeat", headers={"X-Device-Key": device["api_key"]})
    assert ok.status_code == 200 and ok.json()["recorded"] is True
    after = client.get(f"/api/v1/devices/{device['id']}").json()
    assert after["last_heartbeat_at"] is not None
    assert after["link_state"] == "online" and after["online"] is True
    assert client.post("/api/v1/device/heartbeat", headers={"X-Device-Key": "wrong"}).status_code == 401
    post(client, f"/api/v1/devices/{device['id']}/deactivate")
    assert client.post("/api/v1/device/heartbeat", headers={"X-Device-Key": device["api_key"]}).status_code == 401
    assert client.get(f"/api/v1/devices/{device['id']}").json()["link_state"] == "inactive"


def test_rotated_device_key_revokes_the_old_key(client, admin):
    _room, device = _world(client)
    assert _scan(client, device["api_key"], "BBBBBBBB", "r1").status_code == 200
    rotated = post(client, f"/api/v1/devices/{device['id']}/rotate-key")
    assert rotated.status_code == 200
    assert _scan(client, device["api_key"], "BBBBBBBB", "r2").status_code == 401
    assert _scan(client, rotated.json()["api_key"], "BBBBBBBB", "r3").status_code == 200


def test_a_device_cannot_use_another_devices_verification_session(client, admin):
    room, device = _world(client)
    other = post(client, "/api/v1/devices", json={"device_id": "other-node", "name": "Other", "classroom_id": room["id"], "device_type": "esp32_node"}).json()
    ada = _student(client, "X1", "Ada", "L")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-x").json()
    stolen = _image(client, other["api_key"], pending["session_id"], "probe:AAA")
    assert stolen.status_code == 404
    assert client.get(f"/api/v1/device/sessions/{pending['session_id']}", headers={"X-Device-Key": other["api_key"]}).status_code == 404
    assert attendance_count() == 0


# ---------------------------------------------------------------- concurrency over real HTTP


class _Server:
    def __init__(self):
        from app.main import app

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.port = sock.getsockname()[1]
        sock.close()
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        for _ in range(100):
            if self.server.started:
                return self
            time.sleep(0.05)
        raise RuntimeError("test server did not start")

    def __exit__(self, *_):
        self.server.should_exit = True
        self.thread.join(timeout=10)

    @property
    def base(self):
        return f"http://127.0.0.1:{self.port}"


def _setup_one_student(client):
    room, device = _world(client)
    ada = _student(client, "K1", "Ada", "L")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    return device


def test_concurrent_retries_of_one_event_create_one_pending_session(client, admin):
    device = _setup_one_student(client)
    with _Server() as server:
        def send(_):
            return httpx.post(
                f"{server.base}/api/v1/device/rfid/scans",
                json={"device_id": "classroom-node-01", "event_id": "same-event", "card_uid": "AAAA1111"},
                headers={"X-Device-Key": device["api_key"]},
                timeout=30,
            )

        with ThreadPoolExecutor(max_workers=12) as pool:
            responses = list(pool.map(send, range(12)))
    statuses = sorted(response.status_code for response in responses)
    assert all(code in (200, 409) for code in statuses), statuses
    ok = [response.json() for response in responses if response.status_code == 200]
    assert ok, "at least one request must succeed"
    assert {item["session_id"] for item in ok} == {ok[0]["session_id"]}
    assert all(item["result_code"] == "VERIFICATION_PENDING" for item in ok)
    db = _session()
    try:
        assert db.scalar(select(func.count()).select_from(VerificationSession)) == 1
        assert db.scalar(select(func.count()).select_from(DeviceEvent)) == 1
    finally:
        db.close()
    assert attendance_count() == 0


def test_concurrent_distinct_events_and_images_create_at_most_one_attendance(client, admin):
    device = _setup_one_student(client)
    with _Server() as server:
        headers = {"X-Device-Key": device["api_key"]}
        pendings = []
        for index in range(8):
            reply = httpx.post(
                f"{server.base}/api/v1/device/rfid/scans",
                json={"device_id": "classroom-node-01", "event_id": f"evt-{index}", "card_uid": "AAAA1111"},
                headers=headers,
                timeout=30,
            )
            assert reply.status_code == 200, reply.text
            pendings.append(reply.json()["session_id"])
        png = make_tagged_png("probe:AAA")

        def upload(session_id):
            return httpx.post(
                f"{server.base}/api/v1/device/sessions/{session_id}/image",
                files={"image": ("f.png", png, "image/png")},
                headers=headers,
                timeout=30,
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(upload, pendings))
    assert all(response.status_code == 200 for response in responses), [response.text for response in responses]
    codes = sorted(response.json()["result_code"] for response in responses)
    assert codes.count("FACE_VERIFIED") == 1, codes
    assert codes.count("ALREADY_MARKED") == 7, codes
    created = [response.json()["attendance_created"] for response in responses]
    assert created.count(True) == 1
    assert attendance_count() == 1


def test_concurrent_enrollment_requests_do_not_duplicate(client, admin):
    ada = _student(client, "CE1", "Ada", "L")
    group, course_id = _class_and_course(client, "CESEC", "CEC")
    assert post(client, f"/api/v1/school-classes/{group['id']}/students", json={"student_id": ada["id"]}).status_code == 201
    tokens = csrf_headers(client)
    cookies = dict(client.cookies)
    with _Server() as server:
        def enroll(_):
            return httpx.post(
                f"{server.base}/api/v1/courses/{course_id}/enrollments",
                json={"student_id": ada["id"], "school_class_id": group["id"]},
                headers=tokens,
                cookies=cookies,
                timeout=30,
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(enroll, range(8)))
    assert all(response.status_code in (201, 409) for response in responses), [response.text for response in responses]
    assert sum(1 for response in responses if response.status_code == 201) >= 1
    db = _session()
    try:
        assert db.scalar(select(func.count()).select_from(Enrollment).where(Enrollment.student_id == ada["id"])) == 1
    finally:
        db.close()


def test_production_refuses_a_substitute_recognition_adapter(client):
    from app.recognition.factory import set_recognition_adapter
    from tests.fakes import ScriptedRecognitionAdapter

    settings = get_settings()
    settings.environment = "production"
    try:
        with pytest.raises(RuntimeError):
            set_recognition_adapter(ScriptedRecognitionAdapter())
    finally:
        settings.environment = "test"


def test_patching_the_class_of_an_active_enrollment_is_a_transfer(client, admin):
    ada = _student(client, "P1", "Ada", "L")
    class_a, course_id = _class_and_course(client, "PSEC-A", "PMATH")
    class_b, _ = _class_and_course(client, "PSEC-B", "PMATH")
    assert post(client, f"/api/v1/school-classes/{class_a['id']}/students", json={"student_id": ada["id"]}).status_code == 201
    enrolled = post(client, f"/api/v1/courses/{course_id}/enrollments", json={"student_id": ada["id"], "school_class_id": class_a["id"]}).json()
    moved = patch(client, f"/api/v1/enrollments/{enrolled['id']}", json={"school_class_id": class_b["id"]})
    assert moved.status_code == 200, moved.text
    assert moved.json()["id"] != enrolled["id"]
    rows = client.get("/api/v1/enrollments", params={"student_id": ada["id"], "active_only": "false"}).json()
    assert sorted((row["school_class_id"], row["is_active"]) for row in rows) == sorted([(class_a["id"], False), (class_b["id"], True)])


def test_transfer_keeps_enrollment_history_and_existing_attendance(client, admin):
    from tests.conftest import attendance_count
    from tests.factories import open_manual_session
    from tests.test_system import _card, _enroll, _student as sys_student, _world

    room, device = _world(client)
    ada = sys_student(client, "TR1", "Ada", "L")
    assert _card(client, ada["id"], "DD11EE22").status_code == 201
    assert _enroll(client, ada["id"], "embed:TRN").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]], code="TRA")
    headers = {"X-Device-Key": device["api_key"]}
    scan = client.post("/api/v1/device/rfid/scans", json={"device_id": "classroom-node-01", "event_id": "tr-1", "card_uid": "DD11EE22"}, headers=headers)
    sid = scan.json()["session_id"]
    from tests.fakes import make_tagged_png
    done = client.post(f"/api/v1/device/sessions/{sid}/image", files={"image": ("frame.jpg", make_tagged_png("probe:TRN"), "image/jpeg")}, headers=headers)
    assert done.json()["result_code"] == "FACE_VERIFIED"
    assert attendance_count() == 1

    before = client.get("/api/v1/enrollments", params={"student_id": ada["id"], "active_only": "false"}).json()
    assert len(before) == 1
    target = post(client, "/api/v1/school-classes", json={"name": "Year TRB", "code": "TRB"}).json()
    assert post(client, f"/api/v1/school-classes/{target['id']}/students", json={"student_id": ada["id"]}).status_code == 201
    moved = post(client, f"/api/v1/enrollments/{before[0]['id']}/transfer", json={"school_class_id": target["id"]})
    assert moved.status_code in (200, 201), moved.text

    after = client.get("/api/v1/enrollments", params={"student_id": ada["id"], "active_only": "false"}).json()
    assert len(after) == 2, "the ended enrollment must remain as history"
    assert sorted(row["is_active"] for row in after) == [False, True]
    assert attendance_count() == 1, "transfer must not delete or duplicate attendance"
    report = client.get(f"/api/v1/attendance/reports/students/{ada['id']}")
    assert report.status_code == 200, report.text


def test_student_number_is_unique_ignoring_case_and_new_duplicates_cannot_be_created(client, admin):
    first = post(client, "/api/v1/students", json={"student_number": "ab-100", "first_name": "A", "last_name": "B", "class_name": "Y"})
    assert first.status_code == 201
    for variant in ("AB-100", " ab-100 ", "Ab-100"):
        again = post(client, "/api/v1/students", json={"student_number": variant, "first_name": "C", "last_name": "D", "class_name": "Y"})
        assert again.status_code == 409, variant
    other = post(client, "/api/v1/students", json={"student_number": "AB-101", "first_name": "C", "last_name": "D", "class_name": "Y"}).json()
    assert patch(client, f"/api/v1/students/{other['id']}", json={"student_number": "AB-100"}).status_code == 409
    # The database itself refuses it too, independent of the service check.
    db = _session()
    try:
        db.add(Student(student_number="Ab-100", first_name="x", last_name="y", class_name="z", is_active=True, created_at=utcnow(), updated_at=utcnow()))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
    finally:
        db.close()
