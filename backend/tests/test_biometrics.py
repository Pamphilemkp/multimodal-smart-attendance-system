"""Consent, revocation, retention, encryption and leakage checks (scripted recognizer; see test_real_recognition.py for the real one)."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models import AuditLog, BiometricConsent, FaceTemplate, Student
from tests.conftest import attendance_count, post, delete as http_delete
from tests.factories import open_manual_session
from tests.fakes import make_tagged_png
from tests.test_system import _card, _enroll, _image, _scan, _student, _world


def _ready(client):
    room, device = _world(client)
    ada = _student(client, "BIO1", "Ada", "L")
    assert _card(client, ada["id"], "BB11CC22").status_code == 201
    return room, device, ada


def test_enrollment_without_consent_stores_nothing(client, admin):
    room, device, ada = _ready(client)
    refused = post(
        client,
        f"/api/v1/students/{ada['id']}/face/enroll",
        files={"image": ("face.png", make_tagged_png("embed:AAA"), "image/png")},
        data={"consent_acknowledged": "false"},
    )
    assert refused.status_code == 400
    with get_session_factory()() as db:
        assert db.scalar(select(FaceTemplate.id)) is None
        assert db.scalar(select(BiometricConsent.id)) is None


def test_consent_row_exists_with_actor_and_purpose_when_enrolled(client, admin):
    room, device, ada = _ready(client)
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    with get_session_factory()() as db:
        consent = db.scalars(select(BiometricConsent)).one()
        assert consent.purpose == "attendance_verification" and consent.is_active and consent.granted_by_user_id is not None
        assert consent.granted_at is not None and consent.revoked_at is None
        actions = {row.action for row in db.scalars(select(AuditLog))}
        assert {"consent.granted", "face.enrolled"} <= actions


def test_revocation_stops_matching_but_keeps_attendance_history(client, admin):
    room, device, ada = _ready(client)
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    key = device["api_key"]
    first = _scan(client, key, "BB11CC22", "bio-1").json()
    assert _image(client, key, first["session_id"], "probe:AAA").json()["result_code"] == "FACE_VERIFIED"
    assert attendance_count() == 1

    revoked = http_delete(client, f"/api/v1/students/{ada['id']}/face")
    assert revoked.status_code == 200
    with get_session_factory()() as db:
        assert db.scalar(select(FaceTemplate.id)) is None, "templates are deleted on revocation"
        consent = db.scalars(select(BiometricConsent)).one()
        assert consent.is_active is False and consent.revoked_at is not None
        assert "consent.revoked" in {row.action for row in db.scalars(select(AuditLog))}
    assert attendance_count() == 1, "historical attendance must survive revocation"

    # Same face again: the template is gone, so it can never match.
    again = _scan(client, key, "BB11CC22", "bio-2").json()
    result = _image(client, key, again["session_id"], "probe:AAA").json() if again["result_code"] == "VERIFICATION_PENDING" else again
    assert result["result_code"] in {"NO_FACE_TEMPLATE", "ALREADY_MARKED"}
    assert result["result_code"] != "FACE_VERIFIED" or attendance_count() == 1


def test_a_template_left_behind_is_still_unusable_without_active_consent(client, admin):
    room, device, ada = _ready(client)
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    with get_session_factory()() as db:
        consent = db.scalars(select(BiometricConsent)).one()
        consent.is_active = False  # consent withdrawn but a template row somehow remains
        db.commit()
    key = device["api_key"]
    scan = _scan(client, key, "BB11CC22", "bio-3").json()
    final = scan if scan["result_code"] != "VERIFICATION_PENDING" else _image(client, key, scan["session_id"], "probe:AAA").json()
    assert final["result_code"] == "NO_FACE_TEMPLATE"
    assert attendance_count() == 0


def test_embeddings_are_encrypted_and_never_returned_or_logged(client, admin, caplog):
    room, device, ada = _ready(client)
    caplog.set_level(logging.DEBUG)
    enrolled = _enroll(client, ada["id"], "embed:AAA")
    status = client.get(f"/api/v1/students/{ada['id']}/face/status")
    for response in (enrolled, status, client.get(f"/api/v1/students/{ada['id']}")):
        text = response.text.lower()
        assert "embedding" not in text and "sf1" not in text
    with get_session_factory()() as db:
        template = db.scalars(select(FaceTemplate)).one()
        stored = template.encrypted_embedding
    assert stored.startswith("gAAAA"), "Fernet token, not raw float bytes"
    assert "SF1" not in stored
    open_manual_session(client, room["id"], [ada["id"]])
    scan = _scan(client, device["api_key"], "BB11CC22", "bio-4").json()
    _image(client, device["api_key"], scan["session_id"], "probe:BBB")  # wrong face
    bad = client.post(f"/api/v1/device/sessions/{scan['session_id']}/image", files={"image": ("x.jpg", b"garbage", "image/jpeg")}, headers={"X-Device-Key": device["api_key"]})
    assert "embedding" not in bad.text.lower() and "traceback" not in bad.text.lower()
    assert stored not in caplog.text and "gAAAA" not in caplog.text


def test_only_the_encrypted_preview_is_written_never_a_raw_photograph(client, admin, tmp_path, monkeypatch):
    room, device, ada = _ready(client)
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    import tempfile

    tempfile.tempdir = str(tmp_path)
    data_dir = Path(__file__).resolve().parents[1] / "data"
    before = {p for p in data_dir.rglob("*") if p.is_file()}
    try:
        assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
        open_manual_session(client, room["id"], [ada["id"]])
        scan = _scan(client, device["api_key"], "BB11CC22", "bio-5").json()
        _image(client, device["api_key"], scan["session_id"], "probe:AAA")
    finally:
        tempfile.tempdir = None
    leftovers = [p.name for p in tmp_path.rglob("*") if p.is_file() and not p.name.endswith((".db", ".db-wal", ".db-shm", ".db-journal", ".jpg.enc"))]
    assert leftovers == [], f"no temp files for photos, found {leftovers}"
    previews = [p for p in tmp_path.rglob("*.jpg.enc")]
    assert len(previews) == 1 and not previews[0].read_bytes().startswith((b"\xff\xd8", b"\x89PNG")), "only one encrypted preview"
    after = {p for p in data_dir.rglob("*") if p.is_file()}
    assert after == before, "no image files were added to the data folder"


def test_retention_job_is_a_dry_run_by_default_and_keeps_history(client, admin):
    from datetime import timedelta

    from app.core.timeutil import utcnow
    from app.scripts.biometric_retention import run

    room, device, ada = _ready(client)
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    scan = _scan(client, device["api_key"], "BB11CC22", "bio-6").json()
    _image(client, device["api_key"], scan["session_id"], "probe:AAA")
    assert attendance_count() == 1
    # Active student: never touched.
    assert run(0, apply=True) == []
    with get_session_factory()() as db:
        student = db.get(Student, ada["id"])
        student.is_active = False
        student.updated_at = utcnow() - timedelta(days=400)
        db.commit()
    assert run(365, apply=False) == [("BIO1", 1)]
    with get_session_factory()() as db:
        assert db.scalar(select(FaceTemplate.id)) is not None, "dry run deletes nothing"
    assert run(365, apply=True) == [("BIO1", 1)]
    with get_session_factory()() as db:
        assert db.scalar(select(FaceTemplate.id)) is None
        assert db.scalars(select(BiometricConsent)).one().is_active is False
        assert db.get(Student, ada["id"]) is not None
    assert attendance_count() == 1
    assert run(365, apply=True) == [], "second run finds nothing"


def test_profile_photo_is_stored_encrypted_served_to_staff_and_removed_with_the_enrollment(client, admin, tmp_path):
    from app.services import profile_photo

    room, device, ada = _ready(client)
    _enroll(client, ada["id"], "embed:AAA")
    status = client.get(f"/api/v1/students/{ada['id']}/face/status").json()
    assert status["has_photo"] is True
    stored = profile_photo._path(ada["id"])
    assert stored.is_file()
    assert not stored.read_bytes().startswith(b"\xff\xd8"), "the file on disk must be encrypted"
    shown = client.get(f"/api/v1/students/{ada['id']}/face/photo")
    assert shown.status_code == 200
    assert shown.content.startswith(b"\xff\xd8\xff")
    assert "no-store" in shown.headers["cache-control"]
    http_delete(client, f"/api/v1/students/{ada['id']}/face")
    assert not stored.exists()
    assert client.get(f"/api/v1/students/{ada['id']}/face/photo").status_code == 404
