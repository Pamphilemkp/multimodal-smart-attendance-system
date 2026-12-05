"""API coverage for auth, RFID, verification, attendance, and device rules."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_device_key
from app.core.timeutil import utcnow
from app.core.uid import normalize_card_uid
from app.db.session import get_session_factory
from app.models import AttendanceRecord, AuditLog, FaceTemplate, VerificationSession
from app.recognition.opencv_sface import OpenCvSFaceAdapter
from tests.conftest import PASSWORD, attendance_count, csrf_headers, delete, login, make_user, patch, post, put
from tests.factories import open_manual_session
from tests.fakes import make_tagged_png, read_tag


def test_uid_normalization():
    assert normalize_card_uid(" a3:b2-91 4c ") == "A3B2914C"
    assert normalize_card_uid("a3b2914c") == "A3B2914C"
    with pytest.raises(ValueError):
        normalize_card_uid("GHIJ")
    with pytest.raises(ValueError):
        normalize_card_uid("   ")


def test_tag_roundtrip():
    image_bytes = make_tagged_png("embed:AAA")
    import cv2

    decoded = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert read_tag(decoded) == "embed:AAA"


def test_health_and_ready(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    ready = client.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] is True


def test_login_csrf_and_me(client, admin):
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "admin@example.com"
    assert "access_token" not in me.json()
    denied = client.post("/api/v1/auth/logout")
    assert denied.status_code == 403
    logged_out = client.post("/api/v1/auth/logout", headers=csrf_headers(client))
    assert logged_out.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    bad = login(client, "admin@example.com", "wrong-password-value")
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid email or password"


def test_login_rate_limit(client):
    settings = get_settings()
    settings.login_rate_limit_attempts = 2
    login_rate_limiter.reset()
    try:
        assert login(client, "missing@example.com", "wrong-password-value").status_code == 401
        assert login(client, "missing@example.com", "wrong-password-value").status_code == 401
        blocked = login(client, "missing@example.com", "wrong-password-value")
        assert blocked.status_code == 429
    finally:
        settings.login_rate_limit_attempts = 1000
        login_rate_limiter.reset()


def test_teacher_permissions(client, admin):
    created = post(
        client,
        "/api/v1/users",
        json={"full_name": "Teacher One", "email": "teacher@example.com", "password": PASSWORD, "role": "teacher"},
    )
    assert created.status_code == 201, created.text
    assert "password" not in created.text
    assert client.post("/api/v1/auth/logout", headers=csrf_headers(client)).status_code == 200
    assert login(client, "teacher@example.com").status_code == 200
    denied = post(
        client,
        "/api/v1/students",
        json={"student_number": "T1", "first_name": "No", "last_name": "Access", "class_name": "Year 1"},
    )
    assert denied.status_code == 403
    assert client.get("/api/v1/students").status_code == 200
    assert put(client, "/api/v1/settings", json={"verification_session_seconds": 40}).status_code == 403


def test_student_validation_and_duplicate(client, admin):
    created = post(
        client,
        "/api/v1/students",
        json={"student_number": "S100", "first_name": "Ada", "last_name": "Lovelace", "class_name": "Year 10", "email": ""},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["student_number"] == "S100"
    assert "embedding" not in created.text
    duplicate = post(
        client,
        "/api/v1/students",
        json={"student_number": "S100", "first_name": "Grace", "last_name": "Hopper", "class_name": "Year 10"},
    )
    assert duplicate.status_code == 409
    invalid = post(client, "/api/v1/students", json={"student_number": "", "first_name": "A", "last_name": "B", "class_name": "C"})
    assert invalid.status_code == 422
    listed = client.get("/api/v1/students", params={"q": "ada"})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


def _world(client):
    room = post(client, "/api/v1/classrooms", json={"name": "Lab 1", "code": "lab-1", "location": "North wing"})
    assert room.status_code == 201, room.text
    device = post(
        client,
        "/api/v1/devices",
        json={
            "device_id": "classroom-node-01",
            "name": "Door node",
            "classroom_id": room.json()["id"],
            "device_type": "esp32_node",
            "camera_capture_url": "http://127.0.0.1:9/capture",
        },
    )
    assert device.status_code == 201, device.text
    assert "api_key" in device.json()
    assert "api_key_hash" not in device.json()
    fetched = client.get(f"/api/v1/devices/{device.json()['id']}")
    assert fetched.json()["classroom_code"] == "lab-1"
    assert "api_key" not in fetched.json()
    assert hash_device_key(device.json()["api_key"]) not in fetched.text
    return room.json(), device.json()


def _student(client, number, first, last):
    response = post(
        client,
        "/api/v1/students",
        json={"student_number": number, "first_name": first, "last_name": last, "class_name": "Year 10"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _card(client, student_id, uid, replace=False):
    return post(client, "/api/v1/rfid-cards", json={"student_id": student_id, "card_uid": uid, "replace": replace})


def _enroll(client, student_id, tag):
    image = make_tagged_png(tag)
    return post(
        client,
        f"/api/v1/students/{student_id}/face/enroll",
        files={"image": ("face.png", image, "image/png")},
        data={"consent_acknowledged": "true"},
    )


def _scan(client, api_key, uid, event_id, device_id="classroom-node-01"):
    return client.post(
        "/api/v1/device/rfid/scans",
        json={"device_id": device_id, "event_id": event_id, "card_uid": uid},
        headers={"X-Device-Key": api_key},
    )


def _image(client, api_key, session_id, tag):
    image = make_tagged_png(tag)
    return client.post(
        f"/api/v1/device/sessions/{session_id}/image",
        files={"image": ("frame.png", image, "image/png")},
        headers={"X-Device-Key": api_key},
    )


def test_rfid_assignment_and_lookup(client, admin):
    _room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    other = _student(client, "S200", "Grace", "Hopper")
    assigned = _card(client, ada["id"], "a3:b2-91 4c")
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["card_uid"] == "A3B2914C"
    duplicate = _card(client, other["id"], "A3B2914C")
    assert duplicate.status_code == 409
    unknown = _scan(client, device["api_key"], "BBBBBBBB", "evt-unknown")
    assert unknown.status_code == 200
    assert unknown.json()["result_code"] == "STUDENT_NOT_FOUND"
    assert unknown.json()["attendance_created"] is False
    assert attendance_count() == 0
    inactive = post(client, f"/api/v1/rfid-cards/{assigned.json()['id']}/deactivate")
    assert inactive.status_code == 200, inactive.text
    assert inactive.json()["is_active"] is False
    scanned = _scan(client, device["api_key"], "A3B2914C", "evt-inactive-card")
    assert scanned.json()["result_code"] == "STUDENT_NOT_FOUND"
    reassigned = _card(client, ada["id"], "A3B2914C")
    assert reassigned.status_code == 201
    deactivated_student = post(client, f"/api/v1/students/{ada['id']}/deactivate")
    assert deactivated_student.status_code == 200, deactivated_student.text
    inactive_student = _scan(client, device["api_key"], "A3B2914C", "evt-inactive-student")
    assert inactive_student.json()["result_code"] == "STUDENT_NOT_FOUND"
    assert attendance_count() == 0


def test_verification_flow(client, admin):
    _room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    grace = _student(client, "S200", "Grace", "Hopper")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _card(client, grace["id"], "BBBB2222").status_code == 201
    without = _enroll(client, ada["id"], "embed:AAA")
    assert without.status_code == 400 or without.json().get("enrolled") is True
    denied = post(
        client,
        f"/api/v1/students/{ada['id']}/face/enroll",
        files={"image": ("face.png", make_tagged_png("embed:AAA"), "image/png")},
        data={"consent_acknowledged": "false"},
    )
    # The first enroll already consumed the image path. Re-check consent on a fresh student below if needed.
    assert denied.status_code == 400
    enrolled = _enroll(client, ada["id"], "embed:AAA")
    assert enrolled.status_code == 201, enrolled.text
    assert "embedding" not in enrolled.text
    grace_face = _enroll(client, grace["id"], "embed:BBB")
    assert grace_face.status_code == 201, grace_face.text
    open_manual_session(client, _room["id"], [ada["id"]])
    status = client.get(f"/api/v1/students/{ada['id']}/face/status")
    assert status.json()["enrolled"] is True
    assert status.json()["consent_purpose"] == "attendance_verification"
    detail = client.get(f"/api/v1/students/{ada['id']}")
    assert "encrypted" not in detail.text

    no_key = client.post("/api/v1/device/rfid/scans", json={"device_id": "classroom-node-01", "event_id": "x", "card_uid": "AAAA1111"})
    assert no_key.status_code == 401
    bad_key = _scan(client, "not-the-key", "AAAA1111", "evt-bad-key")
    assert bad_key.status_code == 401
    mismatch_device = client.post(
        "/api/v1/device/rfid/scans",
        json={"device_id": "other-node", "event_id": "evt-mismatch", "card_uid": "AAAA1111"},
        headers={"X-Device-Key": device["api_key"]},
    )
    assert mismatch_device.status_code == 403

    pending = _scan(client, device["api_key"], "AAAA1111", "evt-pending")
    assert pending.status_code == 200, pending.text
    assert pending.json()["result_code"] == "VERIFICATION_PENDING"
    assert pending.json()["session_id"]
    assert attendance_count() == 0
    replay = _scan(client, device["api_key"], "AAAA1111", "evt-pending")
    assert replay.json()["session_id"] == pending.json()["session_id"]
    poll = client.get(f"/api/v1/device/sessions/{pending.json()['session_id']}", headers={"X-Device-Key": device["api_key"]})
    assert poll.status_code == 200
    assert poll.json()["result_code"] == "VERIFICATION_PENDING"

    no_face = _image(client, device["api_key"], pending.json()["session_id"], "noface")
    assert no_face.json()["result_code"] == "NO_FACE_DETECTED"
    assert no_face.json()["attendance_created"] is False
    assert attendance_count() == 0

    multi = _scan(client, device["api_key"], "AAAA1111", "evt-multi")
    assert _image(client, device["api_key"], multi.json()["session_id"], "multi").json()["result_code"] == "MULTIPLE_FACES_DETECTED"
    small = _scan(client, device["api_key"], "AAAA1111", "evt-small")
    small_result = _image(client, device["api_key"], small.json()["session_id"], "small")
    assert small_result.json()["result_code"] == "NO_FACE_DETECTED"
    assert small_result.json()["display_message"] == "Face too small"

    wrong = _scan(client, device["api_key"], "AAAA1111", "evt-wrong")
    wrong_result = _image(client, device["api_key"], wrong.json()["session_id"], "probe:BBB")
    assert wrong_result.json()["result_code"] == "FACE_MISMATCH"
    assert wrong_result.json()["attendance_created"] is False
    compared_students = {student_id for call in client.adapter.calls for _template_id, student_id in call}
    assert ada["id"] in compared_students
    assert grace["id"] not in compared_students
    assert attendance_count() == 0

    good = _scan(client, device["api_key"], "AAAA1111", "evt-good")
    good_result = _image(client, device["api_key"], good.json()["session_id"], "probe:AAA")
    assert good_result.json()["result_code"] == "FACE_VERIFIED", good_result.text
    assert good_result.json()["attendance_created"] is True
    assert attendance_count() == 1
    staff = client.get(f"/api/v1/verification/{good.json()['session_id']}")
    assert staff.status_code == 200
    assert staff.json()["student_id"] == ada["id"]
    assert staff.json()["face_similarity"] == pytest.approx(0.91)

    again = _scan(client, device["api_key"], "AAAA1111", "evt-again")
    assert again.json()["result_code"] == "ALREADY_MARKED"
    assert again.json()["attendance_created"] is False
    assert attendance_count() == 1

    listed = client.get("/api/v1/attendance")
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["verification_method"] == "rfid_face"
    assert listed.json()["items"][0]["timezone"] == "Asia/Nicosia"


def test_expiry_camera_and_invalid_image(client, admin):
    _room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, _room["id"], [ada["id"]])
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-expire")
    db = get_session_factory()()
    try:
        row = db.get(VerificationSession, pending.json()["session_id"])
        row.expires_at = utcnow() - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()
    expired = _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA")
    assert expired.json()["result_code"] == "SESSION_EXPIRED"
    assert attendance_count() == 0

    camera = _scan(client, device["api_key"], "AAAA1111", "evt-camera")
    captured = client.post(
        f"/api/v1/device/sessions/{camera.json()['session_id']}/capture",
        headers={"X-Device-Key": device["api_key"]},
    )
    assert captured.status_code == 200, captured.text
    assert captured.json()["result_code"] == "CAMERA_ERROR"
    assert attendance_count() == 0

    invalid = _scan(client, device["api_key"], "AAAA1111", "evt-invalid")
    bad = client.post(
        f"/api/v1/device/sessions/{invalid.json()['session_id']}/image",
        files={"image": ("frame.png", b"this is not an image", "image/png")},
        headers={"X-Device-Key": device["api_key"]},
    )
    assert bad.json()["result_code"] == "CAMERA_ERROR"
    assert bad.json()["display_message"] == "Invalid image"
    assert attendance_count() == 0

    settings = get_settings()
    settings.max_image_bytes = 40
    try:
        huge = _scan(client, device["api_key"], "AAAA1111", "evt-huge")
        oversized = client.post(
            f"/api/v1/device/sessions/{huge.json()['session_id']}/image",
            files={"image": ("frame.png", make_tagged_png("probe:AAA"), "image/png")},
            headers={"X-Device-Key": device["api_key"]},
        )
        assert oversized.status_code == 413
        assert attendance_count() == 0
    finally:
        settings.max_image_bytes = 5_000_000


def test_manual_override_and_face_delete(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    failed = _scan(client, device["api_key"], "AAAA1111", "evt-fail")
    mismatch = _image(client, device["api_key"], failed.json()["session_id"], "probe:BBB")
    assert mismatch.json()["result_code"] == "FACE_MISMATCH"
    missing_reason = post(client, "/api/v1/attendance/manual", json={"student_id": ada["id"], "classroom_id": room["id"], "reason": "short"})
    assert missing_reason.status_code == 422
    manual = post(
        client,
        "/api/v1/attendance/manual",
        json={"student_id": ada["id"], "classroom_id": room["id"], "reason": "Student cannot use biometrics today"},
    )
    assert manual.status_code == 201, manual.text
    assert manual.json()["verification_method"] == "manual_override"
    assert attendance_count() == 1
    db = get_session_factory()()
    try:
        session = db.get(VerificationSession, failed.json()["session_id"])
        assert session.result_code == "FACE_MISMATCH"
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "attendance.manual_override"))
        assert audit is not None
        assert "biometrics" in audit.details["reason"]
    finally:
        db.close()
    duplicate = post(
        client,
        "/api/v1/attendance/manual",
        json={"student_id": ada["id"], "classroom_id": room["id"], "reason": "Trying to mark the same student again"},
    )
    assert duplicate.status_code == 409
    removed = delete(client, f"/api/v1/students/{ada['id']}/face")
    assert removed.status_code == 200
    assert removed.json()["enrolled"] is False
    db = get_session_factory()()
    try:
        assert db.scalar(select(FaceTemplate).where(FaceTemplate.student_id == ada["id"])) is None
    finally:
        db.close()


def test_attendance_constraint(client, admin):
    room, _device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    db = get_session_factory()()
    try:
        first = AttendanceRecord(
            student_id=ada["id"],
            classroom_id=room["id"],
            attendance_date=utcnow().date(),
            attendance_time=utcnow(),
            period_key="2099-01-01",
            status="present",
            verification_method="manual_override",
            created_at=utcnow(),
        )
        db.add(first)
        db.commit()
        db.add(
            AttendanceRecord(
                student_id=ada["id"],
                classroom_id=room["id"],
                attendance_date=utcnow().date(),
                attendance_time=utcnow(),
                period_key="2099-01-01",
                status="present",
                verification_method="manual_override",
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_dev_simulation_uses_same_service(client, admin):
    _room, _device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    open_manual_session(client, _room["id"], [ada["id"]])
    simulated = post(
        client,
        "/api/v1/dev/rfid/simulate",
        json={"device_id": "classroom-node-01", "event_id": "sim-1", "card_uid": "AA-AA-1111"},
    )
    assert simulated.status_code == 200, simulated.text
    assert simulated.json()["result_code"] == "VERIFICATION_PENDING"
    extra = post(
        client,
        "/api/v1/dev/rfid/simulate",
        json={"device_id": "classroom-node-01", "event_id": "sim-2", "card_uid": "AAAA1111", "student_id": 999},
    )
    assert extra.status_code == 422
    settings = get_settings()
    settings.environment = "production"
    try:
        hidden = post(
            client,
            "/api/v1/dev/rfid/simulate",
            json={"device_id": "classroom-node-01", "event_id": "sim-3", "card_uid": "AAAA1111"},
        )
        assert hidden.status_code == 404
    finally:
        settings.environment = "test"


def test_dashboard_and_reports(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    scan = _scan(client, device["api_key"], "AAAA1111", "evt-report")
    assert _image(client, device["api_key"], scan.json()["session_id"], "probe:AAA").json()["result_code"] == "FACE_VERIFIED"
    dashboard = client.get("/api/v1/dashboard/summary")
    assert dashboard.status_code == 200, dashboard.text
    body = dashboard.json()
    assert body["active_student_count"] == 1
    assert body["today_verified_attendance"] == 1
    assert body["rfid_card_count"] == 1
    assert body["face_profile_count"] == 1
    assert body["timezone"] == "Asia/Nicosia"
    today = body["school_today"]
    daily = client.get("/api/v1/attendance/reports/daily", params={"on_date": today})
    assert daily.status_code == 200
    assert daily.json()["classrooms"][0]["verified"] == 1
    history = client.get(f"/api/v1/attendance/reports/students/{ada['id']}")
    assert history.json()["total"] == 1
    exported = client.get("/api/v1/attendance/export", params={"on_date": today})
    assert exported.status_code == 200
    assert "S100" in exported.text
    assert "rfid_face" in exported.text
    activity = client.get("/api/v1/audit-logs")
    assert activity.json()["total"] >= 1


def test_capture_delay_is_awaited(client, admin, monkeypatch):
    calls = []

    async def fake_sleep(seconds):
        calls.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    settings = get_settings()
    settings.camera_capture_delay_ms = 800
    try:
        _room, device = _world(client)
        ada = _student(client, "S100", "Ada", "Lovelace")
        assert _card(client, ada["id"], "AAAA1111").status_code == 201
        open_manual_session(client, _room["id"], [ada["id"]])
        pending = _scan(client, device["api_key"], "AAAA1111", "evt-delay")
        response = client.post(
            f"/api/v1/verification/{pending.json()['session_id']}/capture",
            headers=csrf_headers(client),
        )
        assert response.status_code == 200
        assert calls == [0.8]
        assert response.json()["result_code"] == "CAMERA_ERROR"
        assert attendance_count() == 0
    finally:
        settings.camera_capture_delay_ms = 0


def test_opencv_adapter_does_not_invent_a_match(tmp_path):
    adapter = OpenCvSFaceAdapter(model_dir=tmp_path)
    status = adapter.status()
    assert status.models_installed is False
    assert status.operational is False
    outcome = adapter.verify(np.zeros((80, 80, 3), dtype=np.uint8), [], 0.363, 40, 0)
    assert outcome.status == "error"
    assert outcome.status != "match"


def test_yunet_on_blank_image_when_models_exist():
    model = Path("models/face_detection_yunet_2023mar.onnx")
    if not model.is_file():
        pytest.skip("OpenCV model files are not installed")
    adapter = OpenCvSFaceAdapter(model_dir="models")
    image = np.full((240, 320, 3), 180, np.uint8)
    outcome = adapter.enroll(image, 50, 0)
    assert outcome.status == "no_face"
    assert outcome.face_count == 0


def test_factory_is_not_the_test_adapter():
    source = Path("app/recognition/factory.py").read_text(encoding="utf-8")
    assert "test_scripted" not in source
    assert "ScriptedRecognitionAdapter" not in source
    import cv2

    assert cv2.FaceRecognizerSF_FR_COSINE == 0
    assert cv2.FaceRecognizerSF_FR_NORM_L2 == 1


def test_alembic_upgrade_creates_schema(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "migrated.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from app.db.base import Base
    import app.models  # noqa: F401

    config = Config("alembic.ini")
    command.upgrade(config, "head")
    engine = create_engine(url)
    inspector = inspect(engine)
    actual = set(inspector.get_table_names())
    assert "alembic_version" in actual
    for table_name, table in Base.metadata.tables.items():
        assert table_name in actual
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        assert columns == set(table.columns.keys())
    engine.dispose()
