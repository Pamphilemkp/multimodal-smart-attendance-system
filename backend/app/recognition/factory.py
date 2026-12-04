"""Production recognizer selection.

The scripted test adapter is not imported here. Tests call set_recognition_adapter.
"""

from __future__ import annotations

from app.recognition.base import AdapterStatus, FaceRead, TemplateView
from app.recognition.opencv_sface import OpenCvSFaceAdapter

_adapter: OpenCvSFaceAdapter | None = None


def get_recognition_adapter():
    global _adapter
    if _adapter is None:
        _adapter = OpenCvSFaceAdapter()
    return _adapter


def set_recognition_adapter(adapter) -> None:
    global _adapter
    _adapter = adapter


__all__ = [
    "AdapterStatus",
    "FaceRead",
    "TemplateView",
    "get_recognition_adapter",
    "set_recognition_adapter",
]
