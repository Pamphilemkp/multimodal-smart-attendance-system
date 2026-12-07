"""Optional profile photo shown on the student page.

Stored only when consent is recorded at enrollment: one small JPEG (longest side 360 px),
encrypted with the same Fernet key as the face templates, in a file next to the database
(or PROFILE_PHOTO_DIR). It is never used for recognition, never sent to a device, and is
removed with the enrollment, the consent, the student, or the retention tool.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import cv2
import numpy as np
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

logger = logging.getLogger(__name__)
MAX_SIDE = 360


def _directory() -> Path:
    settings = get_settings()
    override = os.environ.get("PROFILE_PHOTO_DIR")
    if override:
        return Path(override)
    url = settings.database_url
    if url.startswith("sqlite:///"):
        return Path(url[len("sqlite:///"):]).resolve().parent / "profile_photos"
    return Path("./data/profile_photos").resolve()


def _path(student_id: int) -> Path:
    return _directory() / f"{int(student_id)}.jpg.enc"


def save_photo(student_id: int, image: np.ndarray) -> bool:
    """Store a downscaled, encrypted copy. Returns False (and logs) if it could not be written."""
    try:
        height, width = image.shape[:2]
        scale = min(1.0, MAX_SIDE / max(height, width))
        if scale < 1.0:
            image = cv2.resize(image, (max(1, int(width * scale)), max(1, int(height * scale))), interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            return False
        token = Fernet(get_settings().face_embedding_key.encode("utf-8")).encrypt(encoded.tobytes())
        target = _path(student_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(token)
        os.replace(temporary, target)
        return True
    except Exception:  # noqa: BLE001 - a missing preview must never break enrollment
        logger.warning("Profile photo for student %s was not stored", student_id)
        return False


def has_photo(student_id: int) -> bool:
    return _path(student_id).is_file()


def load_photo(student_id: int) -> bytes | None:
    target = _path(student_id)
    if not target.is_file():
        return None
    try:
        return Fernet(get_settings().face_embedding_key.encode("utf-8")).decrypt(target.read_bytes())
    except (InvalidToken, OSError):
        return None


def delete_photo(student_id: int) -> None:
    try:
        _path(student_id).unlink(missing_ok=True)
    except OSError:
        logger.warning("Profile photo for student %s could not be removed", student_id)
