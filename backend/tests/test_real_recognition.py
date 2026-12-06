"""REAL OpenCV YuNet + SFace tests. No scripted adapter, no tagged images.

These need two things that are not in Git:
  * the ONNX models:      python -m app.scripts.download_models models   (or tools/fetch_models.md)
  * a folder of real photos named in REAL_FACE_FIXTURES with
        person_a.jpg   (one clear frontal face, at least 150 px)
        person_b.jpg   (a DIFFERENT person, clear frontal face)
Without both, every test here is SKIPPED, never faked. A skipped run proves nothing about recognition.

Be clear about what passing means: these show that the real pipeline loads, detects, embeds,
rejects bad input, and keeps two different people apart on THE PHOTOS SUPPLIED. Variants of one
photo (resize, JPEG, brightness) are NOT independent samples, so these tests say nothing about
false-accept or false-reject RATES. Those need many consenting people (see tools/eval_recognition.py
and docs/face-recognition.md).
"""

from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.recognition.base import TemplateView
from app.recognition.factory import set_recognition_adapter
from app.recognition.opencv_sface import OpenCvSFaceAdapter
from tests.conftest import attendance_count, post
from tests.factories import open_manual_session
from tests.test_system import _card, _student, _world

MODELS = Path(__file__).resolve().parents[1] / "models"
FIXTURES = Path(os.environ["REAL_FACE_FIXTURES"]) if os.environ.get("REAL_FACE_FIXTURES") else None
THRESHOLD = 0.363  # the documented default. Never tuned to make these pass.

models_present = (MODELS / "face_detection_yunet_2023mar.onnx").exists() and (MODELS / "face_recognition_sface_2021dec.onnx").exists()
photos_present = FIXTURES is not None and (FIXTURES / "person_a.jpg").exists() and (FIXTURES / "person_b.jpg").exists()
pytestmark = [
    pytest.mark.real_recognition,
    pytest.mark.skipif(not models_present, reason="OpenCV model files are not installed (backend/models)"),
    pytest.mark.skipif(not photos_present, reason="REAL_FACE_FIXTURES does not point at person_a.jpg and person_b.jpg"),
]


@pytest.fixture(scope="module")
def adapter():
    real = OpenCvSFaceAdapter(MODELS)
    status = real.status()
    assert status.operational, status.message
    return real


def _img(name):
    image = cv2.imdecode(np.fromfile(FIXTURES / name, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert image is not None
    return image


def _jpeg(image, quality=90):
    ok, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    assert ok
    return buffer.tobytes()


def _template(adapter, image):
    outcome = adapter.enroll(image, min_face_size=50, min_blur_variance=0)
    assert outcome.status == "ok", outcome.message
    return TemplateView(template_id=1, student_id=1, embedding=outcome.embedding)


def test_models_load_and_report_operational(adapter):
    status = adapter.status()
    assert status.models_installed and status.models_loaded and status.operational
    assert "cosine" in status.metric.lower()


def test_real_enrollment_makes_a_128_float_embedding(adapter):
    from app.recognition.opencv_sface import unpack_embedding

    outcome = adapter.enroll(_img("person_a.jpg"), 50, 0)
    assert outcome.status == "ok"
    assert unpack_embedding(outcome.embedding).shape == (1, 128)


def test_same_person_other_conditions_scores_above_threshold_and_other_person_below(adapter):
    a = _img("person_a.jpg")
    template = _template(adapter, a)
    scores = {}
    dark = cv2.convertScaleAbs(a, alpha=0.7, beta=-15)
    bright = cv2.convertScaleAbs(a, alpha=1.15, beta=25)
    small = cv2.resize(a, None, fx=0.7, fy=0.7, interpolation=cv2.INTER_AREA)
    for name, probe in (("identical", a), ("dark", dark), ("bright", bright), ("resized_0.7", small), ("jpeg_q40", cv2.imdecode(np.frombuffer(_jpeg(a, 40), np.uint8), cv2.IMREAD_COLOR))):
        read = adapter.verify(probe, [template], THRESHOLD, 50, 0)
        scores[name] = (read.status, None if read.score is None else round(read.score, 3))
        if name in {"identical", "resized_0.7", "jpeg_q40"}:
            assert read.status == "match", f"{name}: {read.status} {read.score}"
        # "dark" and "bright" are recorded, not required: a rejection there is a real false-reject
        # signal (the detector may not find the face), and the threshold is not changed to hide it.
    other = adapter.verify(_img("person_b.jpg"), [template], THRESHOLD, 20, 0)
    scores["other_person"] = (other.status, None if other.score is None else round(other.score, 3))
    print("\nREAL SCORES (cosine, threshold 0.363):", scores)
    assert other.status in {"mismatch", "too_small", "no_face"}, "a different person must never match"
    assert other.status != "match"


def test_invalid_and_unusable_images_are_rejected_not_matched(adapter):
    a = _img("person_a.jpg")
    template = _template(adapter, a)
    blank = np.full((480, 640, 3), 127, dtype=np.uint8)
    assert adapter.verify(blank, [template], THRESHOLD, 50, 0).status == "no_face"
    noise = np.random.default_rng(1).integers(0, 255, (480, 640, 3), dtype=np.uint8)
    assert adapter.verify(noise, [template], THRESHOLD, 50, 0).status == "no_face"
    tiny = cv2.resize(a, None, fx=0.12, fy=0.12, interpolation=cv2.INTER_AREA)
    assert adapter.verify(tiny, [template], THRESHOLD, 50, 0).status in {"no_face", "too_small"}
    two = np.hstack([a, a])
    assert adapter.verify(two, [template], THRESHOLD, 50, 0).status == "multiple_faces"
    assert adapter.verify(a, [], THRESHOLD, 50, 0).status == "no_template"
    blurred = cv2.GaussianBlur(a, (0, 0), 25)
    assert adapter.verify(blurred, [template], THRESHOLD, 50, 0).status in {"no_face", "mismatch", "too_small"}


def test_full_http_flow_with_the_real_recognizer(client, admin):
    """Enroll with consent, scan, upload: the real adapter decides, and a stranger creates no attendance."""
    real = OpenCvSFaceAdapter(MODELS)
    set_recognition_adapter(real)
    try:
        room, device = _world(client)
        ada = _student(client, "RF1", "Real", "Face")
        assert _card(client, ada["id"], "1A2B3C4D").status_code == 201
        enrolled = post(
            client,
            f"/api/v1/students/{ada['id']}/face/enroll",
            files={"image": ("face.jpg", _jpeg(_img("person_a.jpg")), "image/jpeg")},
            data={"consent_acknowledged": "true"},
        )
        assert enrolled.status_code == 201, enrolled.text
        open_manual_session(client, room["id"], [ada["id"]])
        headers = {"X-Device-Key": device["api_key"]}

        def attempt(event, image_bytes, name="frame.jpg"):
            scan = client.post("/api/v1/device/rfid/scans", json={"device_id": "classroom-node-01", "event_id": event, "card_uid": "1A2B3C4D"}, headers=headers)
            assert scan.json()["result_code"] == "VERIFICATION_PENDING", scan.text
            return client.post(f"/api/v1/device/sessions/{scan.json()['session_id']}/image", files={"image": (name, image_bytes, "image/jpeg")}, headers=headers).json()

        stranger = attempt("rf-1", _jpeg(_img("person_b.jpg")))
        assert stranger["result_code"] != "FACE_VERIFIED" and attendance_count() == 0
        garbage = client.post("/api/v1/device/rfid/scans", json={"device_id": "classroom-node-01", "event_id": "rf-2", "card_uid": "1A2B3C4D"}, headers=headers).json()
        bad = client.post(f"/api/v1/device/sessions/{garbage['session_id']}/image", files={"image": ("frame.jpg", b"not an image at all", "image/jpeg")}, headers=headers)
        assert bad.status_code < 500 and attendance_count() == 0
        genuine = attempt("rf-3", _jpeg(_img("person_a.jpg"), 70))
        assert genuine["result_code"] == "FACE_VERIFIED" and genuine["attendance_created"] is True
        assert attendance_count() == 1
    finally:
        set_recognition_adapter(None)
