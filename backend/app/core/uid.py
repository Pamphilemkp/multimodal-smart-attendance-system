"""RFID UID normalization. Length is not fixed; separators are removed."""

from __future__ import annotations

_SEPARATORS = (" ", ":", "-", ".", "\t", "\r", "\n", "_")


def normalize_card_uid(raw: str) -> str:
    if raw is None:
        raise ValueError("Card UID is required")
    cleaned = str(raw).strip().upper()
    for separator in _SEPARATORS:
        cleaned = cleaned.replace(separator, "")
    if not cleaned or len(cleaned) > 64:
        raise ValueError("Card UID is empty or too long")
    if any(character not in "0123456789ABCDEF" for character in cleaned):
        raise ValueError("Card UID must be hexadecimal")
    return cleaned
