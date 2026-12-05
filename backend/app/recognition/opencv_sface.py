"""YuNet detection and SFace cosine similarity on OpenCV 4.14.

Metric, verified against the installed cv2.FaceRecognizerSF API:
- cv2.FaceRecognizerSF_FR_COSINE is 0
- match(..., FR_COSINE) returns cosine similarity (about 1.0 for identical features)
- cv2.FaceRecognizerSF_FR_NORM_L2 is 1 and returns a distance (0.0 for identical features)
This adapter uses cosine similarity only. The initial threshold 0.363 comes from
the OpenCV Zoo SFace sample. It is a starting point, not a measured accuracy.
"""

from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

from app.core.config import get_settings
from app.recognition.base import AdapterStatus, FaceRead, TemplateView

YUNET_FILENAME = "face_detection_yunet_2023mar.onnx"
SFACE_FILENAME = "face_recognition_sface_2021dec.onnx"
MODEL_NAME = "sface"
MODEL_VERSION = "2021dec"
EMBEDDING_PREFIX = b"SF1"
COSINE_TYPE = int(cv2.FaceRecognizerSF_FR_COSINE)


def pack_embedding(feature: np.ndarray) -> bytes:
    vector = np.ascontiguousarray(feature, dtype=np.float32).reshape(-1)
    return EMBEDDING_PREFIX + vector.tobytes()


def unpack_embedding(blob: bytes) -> np.ndarray:
    if not blob.startswith(EMBEDDING_PREFIX):
        raise ValueError("Unknown embedding format")
    vector = np.frombuffer(blob[len(EMBEDDING_PREFIX) :], dtype=np.float32)
    if vector.size == 0:
        raise ValueError("Empty embedding")
    return np.ascontiguousarray(vector.reshape(1, -1))


class OpenCvSFaceAdapter:
    adapter_name = "opencv_sface"
    model_name = MODEL_NAME
    model_version = MODEL_VERSION
    metric = "cosine"

    def __init__(self, model_dir: str | Path | None = None) -> None:
        configured = model_dir if model_dir is not None else get_settings().recognition_model_dir
        self.model_dir = Path(configured)
        self._detector = None
        self._recognizer = None
        self._load_error = ""
        self._loaded = False
        self._lock = threading.Lock()

    def _paths(self) -> tuple[Path, Path]:
        return self.model_dir / YUNET_FILENAME, self.model_dir / SFACE_FILENAME

    def status(self) -> AdapterStatus:
        yunet, sface = self._paths()
        installed = yunet.is_file() and sface.is_file()
        if installed and not self._loaded and not self._load_error:
            self._ensure_loaded()
        if not installed:
            message = "YuNet and SFace model files are not installed. Run python -m app.scripts.download_models."
        elif self._load_error:
            message = self._load_error
        elif self._loaded:
            message = "Recognition models are loaded. The cosine threshold is an uncalibrated starting point."
        else:
            message = "Recognition models are present but not loaded."
        return AdapterStatus(
            adapter_name=self.adapter_name,
            model_name=self.model_name,
            model_version=self.model_version,
            metric=self.metric,
            models_installed=installed,
            models_loaded=self._loaded,
            operational=self._loaded and installed and not self._load_error,
            message=message,
        )

    def reload(self) -> AdapterStatus:
        with self._lock:
            self._detector = None
            self._recognizer = None
            self._loaded = False
            self._load_error = ""
        return self.status()

    def _ensure_loaded(self) -> bool:
        with self._lock:
            if self._loaded:
                return True
            if self._load_error:
                return False
            yunet, sface = self._paths()
            if not yunet.is_file() or not sface.is_file():
                self._load_error = "YuNet and SFace model files are not installed."
                return False
            try:
                settings = get_settings()
                detector = cv2.FaceDetectorYN.create(
                    str(yunet),
                    "",
                    (320, 320),
                    float(settings.yunet_score_threshold),
                    float(settings.yunet_nms_threshold),
                    5000,
                )
                recognizer = cv2.FaceRecognizerSF.create(str(sface), "")
            except Exception:
                self._load_error = "Recognition models failed to load."
                return False
            self._detector = detector
            self._recognizer = recognizer
            self._loaded = True
            return True

    def enroll(self, image_bgr: np.ndarray, min_face_size: int, min_blur_variance: float) -> FaceRead:
        detected = self._detect_single(image_bgr, min_face_size, min_blur_variance)
        if detected.status != "ok":
            return detected
        embedding = self._embed(image_bgr, detected.embedding_row)
        if embedding is None:
            return FaceRead(status="error", message="Device error", face_count=detected.face_count)
        return FaceRead(status="ok", message="Face template created", embedding=embedding, face_count=1)

    def verify(
        self,
        image_bgr: np.ndarray,
        templates: list[TemplateView],
        threshold: float,
        min_face_size: int,
        min_blur_variance: float,
    ) -> FaceRead:
        compared = [item.template_id for item in templates]
        detected = self._detect_single(image_bgr, min_face_size, min_blur_variance)
        if detected.status != "ok":
            detected.compared_template_ids = compared
            return detected
        if not templates:
            return FaceRead(
                status="no_template",
                message="No enrolled face",
                face_count=1,
                compared_template_ids=compared,
            )
        probe = self._embed(image_bgr, detected.embedding_row)
        if probe is None:
            return FaceRead(status="error", message="Device error", face_count=1, compared_template_ids=compared)
        best = None
        for template in templates:
            try:
                candidate = unpack_embedding(template.embedding)
                probe_vec = unpack_embedding(probe)
                score = float(self._recognizer.match(probe_vec, candidate, COSINE_TYPE))
            except Exception:
                continue
            if best is None or score > best:
                best = score
        if best is None:
            return FaceRead(status="error", message="Device error", face_count=1, compared_template_ids=compared)
        if best >= threshold:
            return FaceRead(
                status="match",
                message="Attendance OK",
                score=best,
                face_count=1,
                compared_template_ids=compared,
            )
        return FaceRead(
            status="mismatch",
            message="Face mismatch",
            score=best,
            face_count=1,
            compared_template_ids=compared,
        )

    def _detect_single(self, image_bgr: np.ndarray, min_face_size: int, min_blur_variance: float) -> FaceRead:
        if not self._ensure_loaded():
            return FaceRead(status="error", message=self._load_error or "Recognition models are not installed.")
        prepared = _even_image(image_bgr)
        height, width = prepared.shape[:2]
        try:
            self._detector.setInputSize((width, height))
            _retval, faces = self._detector.detect(prepared)
        except Exception:
            return FaceRead(status="error", message="Device error")
        if faces is None or len(faces) == 0:
            return FaceRead(status="no_face", message="No face detected", face_count=0)
        if len(faces) > 1:
            return FaceRead(status="multiple_faces", message="Multiple faces", face_count=int(len(faces)))
        row = faces[0]
        face_w = float(row[2])
        face_h = float(row[3])
        if face_w < min_face_size or face_h < min_face_size:
            return FaceRead(status="too_small", message="Face too small", face_count=1)
        if min_blur_variance > 0 and _blur_variance(prepared, row) < min_blur_variance:
            return FaceRead(status="poor_quality", message="Poor face image", face_count=1)
        result = FaceRead(status="ok", message="ok", face_count=1)
        result.embedding_row = row
        return result

    def _embed(self, image_bgr: np.ndarray, face_row: np.ndarray) -> bytes | None:
        prepared = _even_image(image_bgr)
        try:
            aligned = self._recognizer.alignCrop(prepared, face_row)
            feature = self._recognizer.feature(aligned)
        except Exception:
            return None
        if feature is None:
            return None
        return pack_embedding(feature)


def _even_image(image_bgr: np.ndarray) -> np.ndarray:
    height, width = image_bgr.shape[:2]
    pad_bottom = height % 2
    pad_right = width % 2
    if not pad_bottom and not pad_right:
        return image_bgr
    return cv2.copyMakeBorder(image_bgr, 0, pad_bottom, 0, pad_right, cv2.BORDER_CONSTANT, value=(0, 0, 0))


def _blur_variance(image_bgr: np.ndarray, face_row: np.ndarray) -> float:
    x, y, w, h = [int(float(value)) for value in face_row[:4]]
    height, width = image_bgr.shape[:2]
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(width, x + max(w, 1))
    y1 = min(height, y + max(h, 1))
    crop = image_bgr[y0:y1, x0:x1]
    if crop.size == 0:
        return 0.0
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())
