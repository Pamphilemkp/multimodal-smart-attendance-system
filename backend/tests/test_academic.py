"""Sessions, enrollment, timestamps, authorization, and the development simulator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.timeutil import as_utc, local_date, utcnow
from app.db.session import get_session_factory
from app.models import AttendanceRecord, AuditLog, VerificationSession
from tests.conftest import PASSWORD, attendance_count, csrf_headers, login, make_user, post, put
from tests.factories import open_manual_session
from tests.fakes import make_tagged_png
from tests.test_system import _card, _enroll, _image, _scan, _student, _world


def _logout(client):
    assert client.post("/api/v1/auth/logout", headers=csrf_headers(client)).status_code == 200


def test_server_clock_is_the_official_attendance_time(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    lesson = open_manual_session(client, room["id"], [ada["id"]])
    rejected = client.post(
        "/api/v1/device/rfid/scans",
        json={
            "device_id": "classroom-node-01",
            "event_id": "evt-clock",
            "card_uid": "AAAA1111",
            "scanned_at": "2001-01-01T00:00:00Z",
        },
        headers={"X-Device-Key": device["api_key"]},
    )
    assert rejected.status_code == 422
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-official")
    assert pending.json()["result_code"] == "VERIFICATION_PENDING"
    official = datetime(2026, 1, 15, 8, 5, tzinfo=timezone.utc)
    db = get_session_factory()()
    try:
        row = db.get(VerificationSession, pending.json()["session_id"])
        row.rfid_scanned_at = official
        db.commit()
    finally:
        db.close()
    verified = _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA")
    assert verified.json()["result_code"] == "FACE_VERIFIED", verified.text
    db = get_session_factory()()
    try:
        record = db.scalar(select(AttendanceRecord))
        assert as_utc(record.rfid_scanned_at) == official
        assert as_utc(record.attendance_time) == official
        assert record.attendance_date.isoformat() == "2026-01-15"
        assert as_utc(record.verified_at) > official
        assert as_utc(record.recorded_at) >= as_utc(record.verified_at)
        assert record.attendance_session_id == lesson["session"]["id"]
        assert record.course_id == lesson["course"]["id"]
    finally:
        db.close()
    listed = client.get("/api/v1/attendance")
    item = listed.json()["items"][0]
    assert item["rfid_scanned_at_local"].startswith("2026-01-15 10:05")
    assert item["timezone"] == "Asia/Nicosia"
    assert item["verified_at"] is not None
    assert item["recorded_at"] is not None


def test_no_session_unknown_course_and_closed_session(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    grace = _student(client, "S200", "Grace", "Hopper")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _card(client, grace["id"], "BBBB2222").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    assert _enroll(client, grace["id"], "embed:BBB").status_code == 201
    idle = _scan(client, device["api_key"], "AAAA1111", "evt-idle")
    assert idle.json()["result_code"] == "NO_ACTIVE_SESSION"
    assert attendance_count() == 0

    group = post(client, "/api/v1/school-classes", json={"name": "Year 10", "code": "Y10"})
    math = post(client, "/api/v1/courses", json={"name": "Mathematics", "code": "MATH"})
    science = post(client, "/api/v1/courses", json={"name": "Science", "code": "SCI"})
    assert group.status_code == 201
    for student in (ada, grace):
        assert post(client, f"/api/v1/school-classes/{group.json()['id']}/students", json={"student_id": student["id"]}).status_code == 201
    assert post(
        client,
        f"/api/v1/courses/{math.json()['id']}/enrollments",
        json={"student_id": ada["id"], "school_class_id": group.json()["id"]},
    ).status_code == 201
    opened = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": science.json()["id"],
            "school_class_id": group.json()["id"],
            "classroom_id": room["id"],
            "start_time": "08:00:00",
            "end_time": "08:45:00",
            "manual_reason": "Science lesson is the open session",
        },
    )
    assert opened.status_code == 200, opened.text
    assert attendance_count() == 0
    wrong = _scan(client, device["api_key"], "AAAA1111", "evt-wrong-course")
    assert wrong.json()["result_code"] == "STUDENT_NOT_ENROLLED"
    assert attendance_count() == 0

    other = post(client, "/api/v1/school-classes", json={"name": "Year 11", "code": "Y11"})
    assert post(client, f"/api/v1/school-classes/{other.json()['id']}/students", json={"student_id": grace["id"]}).status_code == 201
    assert post(
        client,
        f"/api/v1/courses/{science.json()['id']}/enrollments",
        json={"student_id": grace["id"], "school_class_id": other.json()["id"]},
    ).status_code == 201
    outsider = _scan(client, device["api_key"], "BBBB2222", "evt-other-class")
    assert outsider.json()["result_code"] == "STUDENT_NOT_ENROLLED"

    closed = post(client, f"/api/v1/attendance-sessions/{opened.json()['id']}/close")
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    after = _scan(client, device["api_key"], "AAAA1111", "evt-after-close")
    assert after.json()["result_code"] == "SESSION_CLOSED"
    assert attendance_count() == 0


def test_timetable_resolution_conflict_and_duplicate_session(client, admin):
    room, device = _world(client)
    second = post(client, "/api/v1/classrooms", json={"name": "Lab 2", "code": "LAB-2"})
    assert second.status_code == 201
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    group = post(client, "/api/v1/school-classes", json={"name": "Year 10", "code": "Y10"})
    course = post(client, "/api/v1/courses", json={"name": "Mathematics", "code": "MATH"})
    assert post(client, f"/api/v1/school-classes/{group.json()['id']}/students", json={"student_id": ada["id"]}).status_code == 201
    assert post(
        client,
        f"/api/v1/courses/{course.json()['id']}/enrollments",
        json={"student_id": ada["id"], "school_class_id": group.json()["id"]},
    ).status_code == 201
    weekday = local_date(utcnow(), "Asia/Nicosia").weekday()
    slot = post(
        client,
        "/api/v1/timetable",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group.json()["id"],
            "teacher_user_id": admin["id"],
            "classroom_id": room["id"],
            "day_of_week": weekday,
            "start_time": "08:00:00",
            "end_time": "08:45:00",
        },
    )
    assert slot.status_code == 201, slot.text
    clash = post(
        client,
        "/api/v1/timetable",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group.json()["id"],
            "teacher_user_id": admin["id"],
            "classroom_id": second.json()["id"],
            "day_of_week": weekday,
            "start_time": "08:30:00",
            "end_time": "09:15:00",
        },
    )
    assert clash.status_code == 409
    opened = post(client, "/api/v1/attendance-sessions/open", json={"timetable_entry_id": slot.json()["id"], "course_id": 99999})
    assert opened.status_code == 200, opened.text
    assert opened.json()["course_id"] == course.json()["id"]
    assert opened.json()["activation_mode"] == "timetable"
    assert attendance_count() == 0
    duplicate = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group.json()["id"],
            "classroom_id": room["id"],
            "manual_reason": "Trying to open a second session",
        },
    )
    assert duplicate.status_code == 409, duplicate.text
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-slot")
    assert pending.json()["result_code"] == "VERIFICATION_PENDING"
    assert _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA").json()["result_code"] == "FACE_VERIFIED"
    again = _scan(client, device["api_key"], "AAAA1111", "evt-slot-2")
    assert again.json()["result_code"] == "ALREADY_MARKED"
    replay = _scan(client, device["api_key"], "AAAA1111", "evt-slot")
    assert replay.json()["session_id"] == pending.json()["session_id"]
    assert attendance_count() == 1
    by_class = client.get("/api/v1/timetable", params={"school_class_id": group.json()["id"]})
    by_room = client.get("/api/v1/timetable", params={"classroom_id": room["id"]})
    by_teacher = client.get("/api/v1/timetable", params={"teacher_user_id": admin["id"]})
    assert by_class.json()[0]["id"] == slot.json()["id"]
    assert by_room.json()[0]["id"] == slot.json()["id"]
    assert by_teacher.json()[0]["id"] == slot.json()["id"]


def test_teacher_and_admin_session_authorization(client, admin):
    room, _device = _world(client)
    group = post(client, "/api/v1/school-classes", json={"name": "Year 10", "code": "Y10"})
    course = post(client, "/api/v1/courses", json={"name": "Mathematics", "code": "MATH"})
    created = post(
        client,
        "/api/v1/users",
        json={"full_name": "Teacher One", "email": "teacher@example.com", "password": PASSWORD, "role": "teacher"},
    )
    other = post(
        client,
        "/api/v1/users",
        json={"full_name": "Teacher Two", "email": "other@example.com", "password": PASSWORD, "role": "teacher"},
    )
    assert created.status_code == 201
    _logout(client)
    assert login(client, "teacher@example.com").status_code == 200
    denied = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group.json()["id"],
            "classroom_id": room["id"],
            "manual_reason": "Teacher is not assigned yet",
        },
    )
    assert denied.status_code == 403
    _logout(client)
    assert login(client, "admin@example.com").status_code == 200
    assert post(
        client,
        "/api/v1/teacher-class-assignments",
        json={"user_id": created.json()["id"], "school_class_id": group.json()["id"]},
    ).status_code == 201
    assert post(
        client,
        "/api/v1/teacher-course-assignments",
        json={"user_id": created.json()["id"], "course_id": course.json()["id"], "school_class_id": group.json()["id"]},
    ).status_code == 201
    _logout(client)
    assert login(client, "teacher@example.com").status_code == 200
    opened = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group.json()["id"],
            "classroom_id": room["id"],
            "manual_reason": "Covering the scheduled lesson manually",
        },
    )
    assert opened.status_code == 200, opened.text
    assert opened.json()["activation_mode"] == "manual"
    assert attendance_count() == 0
    _logout(client)
    assert login(client, "other@example.com").status_code == 200
    blocked = post(client, f"/api/v1/attendance-sessions/{opened.json()['id']}/close")
    assert blocked.status_code == 403
    _logout(client)
    assert login(client, "teacher@example.com").status_code == 200
    assert post(client, f"/api/v1/attendance-sessions/{opened.json()['id']}/close").status_code == 200
    _logout(client)
    assert login(client, "admin@example.com").status_code == 200
    admin_open = post(
        client,
        "/api/v1/attendance-sessions/open",
        json={
            "course_id": course.json()["id"],
            "school_class_id": group.json()["id"],
            "classroom_id": room["id"],
            "manual_reason": "Administrator opened the next session",
        },
    )
    assert admin_open.status_code == 200, admin_open.text
    db = get_session_factory()()
    try:
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "attendance_session.manual_open"))
        assert audit is not None
        assert "password" not in str(audit.details)
    finally:
        db.close()
    assert other.status_code == 201


def test_classroom_move_and_closure_block_pending_verification(client, admin):
    room, device = _world(client)
    other = post(client, "/api/v1/classrooms", json={"name": "Lab 2", "code": "LAB-2"})
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    lesson = open_manual_session(client, room["id"], [ada["id"]])
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-move")
    moved = put if False else None
    from tests.conftest import patch

    moved = patch(client, f"/api/v1/devices/{device['id']}", json={"classroom_id": other.json()["id"]})
    assert moved.status_code == 200
    mismatch = _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA")
    assert mismatch.json()["result_code"] == "CLASSROOM_MISMATCH"
    assert attendance_count() == 0
    patch(client, f"/api/v1/devices/{device['id']}", json={"classroom_id": room["id"]})
    assert post(client, f"/api/v1/attendance-sessions/{lesson['session']['id']}/close").status_code == 200
    # The close completes the pending check. A new scan sees the closed session.
    follow = _scan(client, device["api_key"], "AAAA1111", "evt-closed")
    assert follow.json()["result_code"] == "SESSION_CLOSED"
    assert attendance_count() == 0


def test_closure_while_image_is_in_flight(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    lesson = open_manual_session(client, room["id"], [ada["id"]])
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-race")
    db = get_session_factory()()
    try:
        academic_id = lesson["session"]["id"]
        from app.models import AttendanceSession

        academic = db.get(AttendanceSession, academic_id)
        academic.status = "closed"
        db.commit()
    finally:
        db.close()
    result = _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA")
    assert result.json()["result_code"] == "SESSION_CLOSED"
    assert result.json()["attendance_created"] is False
    assert attendance_count() == 0


def test_simulator_webcam_path_and_flag(client, admin):
    room, _device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    settings = get_settings()
    settings.dev_rfid_simulation = False
    try:
        hidden = post(
            client,
            "/api/v1/dev/rfid/simulate",
            json={"device_id": "classroom-node-01", "event_id": "sim-off", "card_uid": "AAAA1111"},
        )
        assert hidden.status_code == 404
        assert "DEV_RFID_SIMULATION=true" in hidden.json()["detail"]
    finally:
        settings.dev_rfid_simulation = True
    settings.environment = "production"
    try:
        hidden = post(
            client,
            "/api/v1/dev/rfid/simulate",
            json={"device_id": "classroom-node-01", "event_id": "sim-prod", "card_uid": "AAAA1111"},
        )
        assert hidden.status_code == 404
    finally:
        settings.environment = "test"
    simulated = post(
        client,
        "/api/v1/dev/rfid/simulate",
        json={"device_id": "classroom-node-01", "event_id": "sim-web", "card_uid": "AAAA1111"},
    )
    assert simulated.status_code == 200, simulated.text
    assert simulated.json()["result_code"] == "VERIFICATION_PENDING"
    staff = client.get(f"/api/v1/verification/{simulated.json()['session_id']}")
    assert staff.json()["student_id"] == ada["id"]
    assert staff.json()["student_name"] == "Ada Lovelace"
    image = make_tagged_png("probe:AAA")
    uploaded = post(
        client,
        f"/api/v1/verification/{simulated.json()['session_id']}/image",
        files={"image": ("frame.jpg", image, "image/jpeg")},
    )
    assert uploaded.json()["result_code"] == "FACE_VERIFIED"
    assert attendance_count() == 1
    mismatch = post(
        client,
        "/api/v1/dev/rfid/simulate",
        json={"device_id": "classroom-node-01", "event_id": "sim-dup", "card_uid": "AAAA1111"},
    )
    assert mismatch.json()["result_code"] == "ALREADY_MARKED"


def test_manual_correction_keeps_the_scan_time(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]], code="Y10B")
    pending = _scan(client, device["api_key"], "AAAA1111", "evt-correct")
    assert _image(client, device["api_key"], pending.json()["session_id"], "probe:AAA").json()["result_code"] == "FACE_VERIFIED"
    listed = client.get("/api/v1/attendance")
    record = listed.json()["items"][0]
    short = put if False else None
    from tests.conftest import patch

    short = patch(client, f"/api/v1/attendance/{record['id']}/correction", json={"status": "excused", "reason": "short"})
    assert short.status_code == 422
    corrected = patch(
        client,
        f"/api/v1/attendance/{record['id']}/correction",
        json={"status": "excused", "reason": "Nurse confirmed the student left after the scan"},
    )
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["status"] == "excused"
    assert corrected.json()["rfid_scanned_at"] == record["rfid_scanned_at"]
    assert corrected.json()["original_status"] in {"present", "late"}
    db = get_session_factory()()
    try:
        audit = db.scalar(select(AuditLog).where(AuditLog.action == "attendance.corrected"))
        assert audit is not None
        assert audit.details["reason"].startswith("Nurse")
        stored = db.get(AttendanceRecord, record["id"])
        assert stored.rfid_scanned_at is not None
    finally:
        db.close()


def test_inactive_device_is_unauthorized(client, admin):
    _room, device = _world(client)
    from tests.conftest import delete

    assert delete(client, f"/api/v1/devices/{device['id']}").status_code == 204
    denied = _scan(client, device["api_key"], "AAAA1111", "evt-dead")
    assert denied.status_code == 401


def test_session_unique_constraint(client, admin):
    room, _device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    lesson = open_manual_session(client, room["id"], [ada["id"]], code="Y10C")
    db = get_session_factory()()
    try:
        now = utcnow()
        common = dict(
            student_id=ada["id"],
            classroom_id=room["id"],
            attendance_session_id=lesson["session"]["id"],
            course_id=lesson["course"]["id"],
            school_class_id=lesson["school_class"]["id"],
            attendance_date=now.date(),
            attendance_time=now,
            period_key=f"session:{lesson['session']['id']}",
            status="present",
            verification_method="rfid_face",
            created_at=now,
            recorded_at=now,
        )
        db.add(AttendanceRecord(**common))
        db.commit()
        db.add(AttendanceRecord(**common))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_settings_timezone_update_rejects_unknown_zone(client, admin):
    rejected = put(client, "/api/v1/settings", json={"school_timezone": "Mars/Olympus"})
    assert rejected.status_code == 422


def test_face_outcomes_still_do_not_mark_attendance(client, admin):
    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]], code="Y10D")
    no_face = _scan(client, device["api_key"], "AAAA1111", "evt-none")
    assert _image(client, device["api_key"], no_face.json()["session_id"], "noface").json()["result_code"] == "NO_FACE_DETECTED"
    multi = _scan(client, device["api_key"], "AAAA1111", "evt-many")
    assert _image(client, device["api_key"], multi.json()["session_id"], "multi").json()["result_code"] == "MULTIPLE_FACES_DETECTED"
    mismatch = _scan(client, device["api_key"], "AAAA1111", "evt-miss")
    assert _image(client, device["api_key"], mismatch.json()["session_id"], "probe:ZZZ").json()["result_code"] == "FACE_MISMATCH"
    assert attendance_count() == 0
    db = get_session_factory()()
    try:
        row = db.get(VerificationSession, no_face.json()["session_id"])
        row.expires_at = utcnow() - timedelta(seconds=5)
        row.status = "pending"
        row.result_code = "VERIFICATION_PENDING"
        db.commit()
    finally:
        db.close()
    expired = _image(client, device["api_key"], no_face.json()["session_id"], "probe:AAA")
    assert expired.json()["result_code"] == "SESSION_EXPIRED"
    camera = _scan(client, device["api_key"], "AAAA1111", "evt-cam")
    captured = client.post(
        f"/api/v1/device/sessions/{camera.json()['session_id']}/capture",
        headers={"X-Device-Key": device["api_key"]},
    )
    assert captured.json()["result_code"] == "CAMERA_ERROR"
    assert attendance_count() == 0


def test_timetable_lesson_opens_by_itself_stays_stopped_and_closes_at_its_end(client, admin, monkeypatch):
    from app.core.config import get_settings
    from app.core.timeutil import combine_local
    from app.db.session import get_session_factory
    from app.services.sessions import sync_timetable_sessions

    monkeypatch.setattr(get_settings(), "auto_timetable_sessions", True)
    room, device = _world(client)
    group = post(client, "/api/v1/school-classes", json={"name": "Year 10", "code": "Y10"})
    course = post(client, "/api/v1/courses", json={"name": "Mathematics", "code": "MATH"})
    today = local_date(utcnow(), "Asia/Nicosia")
    slot = post(client, "/api/v1/timetable", json={
        "course_id": course.json()["id"], "school_class_id": group.json()["id"], "teacher_user_id": admin["id"],
        "classroom_id": room["id"], "day_of_week": today.weekday(), "start_time": "08:00:00", "end_time": "08:45:00",
    })
    assert slot.status_code == 201
    from datetime import time as clock

    def at(hour, minute):
        return combine_local(today, clock(hour, minute), "Asia/Nicosia")

    with get_session_factory()() as db:
        assert sync_timetable_sessions(db, at(7, 30)) == 0, "nothing before the lesson starts"
        assert sync_timetable_sessions(db, at(8, 10)) == 1, "the lesson opens by itself"
        assert sync_timetable_sessions(db, at(8, 11)) == 0, "idempotent"
    from app.models import AttendanceSession

    with get_session_factory()() as db:
        rows = db.scalars(select(AttendanceSession)).all()
        assert len(rows) == 1 and rows[0].activation_mode == "timetable" and rows[0].status == "open"
        session_id = rows[0].id
    assert post(client, f"/api/v1/attendance-sessions/{session_id}/close").status_code == 200
    with get_session_factory()() as db:
        assert sync_timetable_sessions(db, at(8, 20)) == 0, "a stopped lesson is not reopened by the timetable"
        assert db.get(AttendanceSession, session_id).status == "closed"
    # Reopen: the route uses the real clock, so use a manual session that ends 45 minutes from now.
    group2 = post(client, "/api/v1/school-classes", json={"name": "Year 11", "code": "Y11"})
    manual = post(client, "/api/v1/attendance-sessions/open", json={
        "course_id": course.json()["id"], "school_class_id": group2.json()["id"], "classroom_id": room["id"],
        "manual_reason": "Automated reopen test session",
    })
    assert manual.status_code == 200, manual.text
    mid = manual.json()["id"]
    assert post(client, f"/api/v1/attendance-sessions/{mid}/close").status_code == 200
    again = post(client, f"/api/v1/attendance-sessions/{mid}/reopen")
    assert again.status_code == 200 and again.json()["status"] == "open"
    assert post(client, f"/api/v1/attendance-sessions/{mid}/reopen").status_code == 409
    with get_session_factory()() as db:
        timetable_id = session_id
        db.get(AttendanceSession, mid).status = "closed"
        db.commit()
        db.get(AttendanceSession, timetable_id).status = "open"
        db.commit()
        assert sync_timetable_sessions(db, at(8, 50)) == 1, "the timetable ends the lesson"
        closed = db.get(AttendanceSession, timetable_id)
        assert closed.status == "closed" and closed.closed_by_user_id is None
