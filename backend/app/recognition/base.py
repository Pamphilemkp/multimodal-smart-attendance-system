"""Recognition results shared by the OpenCV adapter and tests.

Tests inject their own adapter at the service boundary. That adapter lives
under tests/ and is never selected by the production factory.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AdapterStatus:
    adapter_name: str
    model_name: str
    model_version: str
    metric: str
    models_installed: bool
    models_loaded: bool
    operational: bool
    message: str


@dataclass
class TemplateView:
    template_id: int
    student_id: int
    embedding: bytes


@dataclass
class FaceRead:
    status: str
    message: str
    embedding: bytes | None = None
    score: float | None = None
    face_count: int = 0
    compared_template_ids: list[int] = field(default_factory=list)
