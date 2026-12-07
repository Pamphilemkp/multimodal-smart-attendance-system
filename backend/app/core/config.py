"""Environment configuration. Secrets have no usable defaults."""

from __future__ import annotations

import os
from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDERS = {
    "",
    "change-me",
    "changeme",
    "replace-with-a-long-random-string",
    "replace-with-a-different-long-random-string",
    "replace-with-a-fernet-key",
    "generate-with-fernet",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None if os.environ.get("ENVIRONMENT") == "test" else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    secret_key: str = ""
    jwt_secret: str = ""
    face_embedding_key: str = ""
    database_url: str = "sqlite:///./data/attendance.db"
    cors_origins: str = "http://localhost:3000"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    access_token_minutes: int = 15
    refresh_token_days: int = 7

    school_timezone: str = "Asia/Nicosia"
    # Open a session by itself when a timetable lesson starts, close it when the lesson ends.
    auto_timetable_sessions: bool = True
    late_grace_minutes: int = 5
    verification_session_seconds: int = 30
    camera_capture_delay_ms: int = 800
    camera_timeout_seconds: float = 8
    max_image_bytes: int = 5_000_000
    min_face_size_px: int = 50
    yunet_score_threshold: float = 0.9
    yunet_nms_threshold: float = 0.3
    sface_cosine_threshold: float = 0.363
    min_blur_variance: float = 0
    device_online_seconds: int = 120
    recognition_model_dir: str = "models"

    login_rate_limit_attempts: int = 10
    login_rate_limit_window_seconds: int = 60
    device_scan_rate_limit_attempts: int = 60
    device_scan_rate_limit_window_seconds: int = 60
    device_image_rate_limit_attempts: int = 30
    device_image_rate_limit_window_seconds: int = 60
    # Comma-separated hostnames. Empty means any host that passes the SSRF checks.
    camera_allowed_hosts: str = ""

    dev_rfid_simulation: bool = False
    rfid_serial_enabled: bool = False
    rfid_serial_port: str = "COM3"
    rfid_serial_baud: int = 115200
    rfid_serial_device_id: str = ""

    admin_email: str = ""
    admin_full_name: str = ""
    admin_password: str = ""

    @field_validator("school_timezone")
    @classmethod
    def _timezone(cls, value: str) -> str:
        from app.core.timeutil import require_zone

        cleaned = value.strip()
        require_zone(cleaned)
        return cleaned

    @field_validator("late_grace_minutes")
    @classmethod
    def _grace(cls, value: int) -> int:
        if value < 0 or value > 180:
            raise ValueError("LATE_GRACE_MINUTES must be between 0 and 180")
        return value

    @field_validator("cookie_samesite")
    @classmethod
    def _samesite(cls, value: str) -> str:
        allowed = {"lax", "strict", "none"}
        cleaned = value.lower().strip()
        if cleaned not in allowed:
            raise ValueError("COOKIE_SAMESITE must be lax, strict, or none")
        return cleaned

    @model_validator(mode="after")
    def _check_secrets(self) -> "Settings":
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
        for name in ("secret_key", "jwt_secret", "face_embedding_key"):
            value = getattr(self, name).strip()
            if value.lower() in _PLACEHOLDERS or len(value) < 16:
                raise ValueError(f"{name.upper()} must be set to a long random value")
            setattr(self, name, value)
        if self.secret_key == self.jwt_secret:
            raise ValueError("JWT_SECRET must differ from SECRET_KEY")
        try:
            Fernet(self.face_embedding_key.encode("utf-8"))
        except Exception as exc:
            raise ValueError("FACE_EMBEDDING_KEY must be a url-safe Fernet key") from exc
        origins = self.cors_origin_list
        if not origins or "*" in origins:
            raise ValueError("CORS_ORIGINS must list explicit origins and cannot be *")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def simulation_enabled(self) -> bool:
        return self.environment.lower() != "production" and self.dev_rfid_simulation


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except Exception as exc:
        raise RuntimeError(f"Invalid application configuration: {exc}") from exc
