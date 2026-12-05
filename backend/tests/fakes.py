"""Test-only recognition adapter.

This file is not imported by the production factory. It never reports a match
unless the image tag equals a template that the service actually passed in.
"""

from __future__ import annotations

import cv2
import numpy as np

from app.recognition.base import AdapterStatus, FaceRead, TemplateView


def make_tagged_png(tag: str) -> bytes:
    image = np.full((120, 120, 3), 30, np.uint8)
    raw = tag.encode("ascii")
    image[0, 0] = (len(raw), 255, 7)
    for index, value in enumerate(raw):
        image[1, index, 0] = value
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("Could not encode test image")
    return encoded.tobytes()


def read_tag(image_bgr: np.ndarray) -> str | None:
    if image_bgr is None or image_bgr.shape[0] < 2 or image_bgr.shape[1] < 2:
        return None
    length = int(image_bgr[0, 0, 0])
    if int(image_bgr[0, 0, 1]) != 255 or int(image_bgr[0, 0, 2]) != 7:
        return None
    if length <= 0 or length >= image_bgr.shape[1]:
        return None
    return "".join(chr(int(image_bgr[1, index, 0])) for index in range(length))


class ScriptedRecognitionAdapter:
    adapter_name = "test_scripted"
    model_name = "test_scripted"
    model_version = "1"
    metric = "cosine"

    def __init__(self) -> None:
        self.calls: list[list[tuple[int, int]]] = []

    def status(self) -> AdapterStatus:
        return AdapterStatus(
            adapter_name=self.adapter_name,
            model_name=self.model_name,
            model_version=self.model_version,
            metric=self.metric,
            models_installed=True,
            models_loaded=True,
            operational=True,
            message="Test adapter is active. This is not the production recognizer.",
        )

    def reload(self) -> AdapterStatus:
        return self.status()

    def enroll(self, image_bgr, min_face_size: int, min_blur_variance: float) -> FaceRead:
        tag = read_tag(image_bgr)
        if tag == "noface":
            return FaceRead(status="no_face", message="No face detected", face_count=0)
        if tag == "multi":
            return FaceRead(status="multiple_faces", message="Multiple faces", face_count=2)
        if tag == "small":
            return FaceRead(status="too_small", message="Face too small", face_count=1)
        if tag == "poor":
            return FaceRead(status="poor_quality", message="Poor face image", face_count=1)
        if tag and tag.startswith("embed:"):
            token = tag.split(":", 1)[1]
            return FaceRead(status="ok", message="Face template created", embedding=token.encode("utf-8"), face_count=1)
        return FaceRead(status="error", message="Device error", face_count=0)

    def verify(self, image_bgr, templates: list[TemplateView], threshold: float, min_face_size: int, min_blur_variance: float) -> FaceRead:
        self.calls.append([(item.template_id, item.student_id) for item in templates])
        compared = [item.template_id for item in templates]
        tag = read_tag(image_bgr)
        if tag == "noface":
            return FaceRead(status="no_face", message="No face detected", face_count=0, compared_template_ids=compared)
        if tag == "multi":
            return FaceRead(status="multiple_faces", message="Multiple faces", face_count=2, compared_template_ids=compared)
        if tag == "small":
            return FaceRead(status="too_small", message="Face too small", face_count=1, compared_template_ids=compared)
        if tag == "poor":
            return FaceRead(status="poor_quality", message="Poor face image", face_count=1, compared_template_ids=compared)
        if not templates:
            return FaceRead(status="no_template", message="No enrolled face", face_count=1, compared_template_ids=compared)
        if tag and tag.startswith("probe:"):
            token = tag.split(":", 1)[1].encode("utf-8")
            if any(item.embedding == token for item in templates):
                return FaceRead(status="match", message="Attendance OK", score=0.91, face_count=1, compared_template_ids=compared)
            return FaceRead(status="mismatch", message="Face mismatch", score=0.05, face_count=1, compared_template_ids=compared)
        return FaceRead(status="error", message="Device error", face_count=0, compared_template_ids=compared)
