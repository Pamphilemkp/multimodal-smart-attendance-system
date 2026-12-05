"""Short identifier codes: class, course, classroom, and building.

Whitespace is removed and the typed character order and case are kept.
"st 101" is stored as "st101". "  ST 101  " is stored as "ST101".
Names, descriptions, and device API ids do not use this helper.
"""

from __future__ import annotations

import re

from app.core.errors import AppError

_WHITESPACE = re.compile(r"\s+")


def normalize_short_code(value: str | None) -> str:
    if value is None:
        return ""
    return _WHITESPACE.sub("", str(value).strip())


def require_short_code(value: str | None) -> str:
    cleaned = normalize_short_code(value)
    if not cleaned:
        raise AppError("Code is required", 422)
    return cleaned


def optional_short_code(value: str | None) -> str | None:
    """Blank means no code. Stored NULL so several rows may omit it."""
    cleaned = normalize_short_code(value)
    return cleaned or None
