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
    """Swap the recognizer. Only tests and the offline scenario runner call this.

    Production refuses a substitute outright, so a scripted or fake recognizer can never
    be switched on there, whatever code asks for it.
    """
    global _adapter
    from app.core.config import get_settings

    if adapter is not None and get_settings().environment.lower() == "production":
        raise RuntimeError("A substitute recognition adapter is not allowed when ENVIRONMENT=production")
    _adapter = adapter


__all__ = [
    "AdapterStatus",
    "FaceRead",
    "TemplateView",
    "get_recognition_adapter",
    "set_recognition_adapter",
]
