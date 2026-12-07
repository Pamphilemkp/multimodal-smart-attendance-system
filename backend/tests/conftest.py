import os
import tempfile

from cryptography.fernet import Fernet

os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-value-0123456789abc"
os.environ["JWT_SECRET"] = "test-jwt-secret-value-0123456789abc"
os.environ["FACE_EMBEDDING_KEY"] = Fernet.generate_key().decode()
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mkdtemp(prefix="attendance-bootstrap-") + "/bootstrap.db"
os.environ["CORS_ORIGINS"] = "http://localhost:3000"
os.environ["DEV_RFID_SIMULATION"] = "true"
os.environ["RFID_SERIAL_ENABLED"] = "false"
os.environ["COOKIE_SECURE"] = "false"
os.environ["LOGIN_RATE_LIMIT_ATTEMPTS"] = "1000"
os.environ["CAMERA_CAPTURE_DELAY_MS"] = "0"
os.environ["SCHOOL_TIMEZONE"] = "Asia/Nicosia"
os.environ["AUTO_TIMETABLE_SESSIONS"] = "false"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.rate_limit import device_rate_limiter, login_rate_limiter
from app.core.security import hash_password
from app.core.timeutil import utcnow
from app.db.base import Base
from app.db.session import get_engine, get_session_factory, reset_engine
from app.models import User
from app.recognition.factory import set_recognition_adapter
from tests.fakes import ScriptedRecognitionAdapter

PASSWORD = "correct-horse-battery"


@pytest.fixture
def client(tmp_path):
    settings = get_settings()
    # TEST_DATABASE_URL runs the suite against another engine (for example a throw-away PostgreSQL
    # database that the tests may DROP and recreate). Unset, every test gets its own SQLite file.
    external = os.environ.get("TEST_DATABASE_URL")
    settings.database_url = external or "sqlite:///" + (tmp_path / "test.db").as_posix()
    settings.environment = "test"
    settings.camera_capture_delay_ms = 0
    settings.camera_timeout_seconds = 1
    settings.max_image_bytes = 5_000_000
    settings.dev_rfid_simulation = True
    settings.login_rate_limit_attempts = 1000
    settings.device_scan_rate_limit_attempts = 1000
    settings.device_image_rate_limit_attempts = 1000
    settings.camera_allowed_hosts = ""
    settings.verification_session_seconds = 30
    settings.school_timezone = "Asia/Nicosia"
    settings.sface_cosine_threshold = 0.363
    settings.min_face_size_px = 50
    settings.min_blur_variance = 0
    login_rate_limiter.reset()
    device_rate_limiter.reset()
    reset_engine()
    import app.models  # noqa: F401

    if external:
        Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    adapter = ScriptedRecognitionAdapter()
    set_recognition_adapter(adapter)
    from app.main import app

    with TestClient(app) as test_client:
        test_client.adapter = adapter
        yield test_client
    set_recognition_adapter(None)
    reset_engine()


def csrf_headers(client) -> dict:
    if "csrf_token" not in client.cookies:
        response = client.get("/api/v1/auth/csrf")
        assert response.status_code == 200, response.text
    token = client.cookies.get("csrf_token")
    assert token
    return {"X-CSRF-Token": token}


def login(client, email: str, password: str = PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}, headers=csrf_headers(client))


def post(client, url: str, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.update(csrf_headers(client))
    return client.post(url, headers=headers, **kwargs)


def patch(client, url: str, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.update(csrf_headers(client))
    return client.patch(url, headers=headers, **kwargs)


def put(client, url: str, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.update(csrf_headers(client))
    return client.put(url, headers=headers, **kwargs)


def delete(client, url: str, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.update(csrf_headers(client))
    return client.delete(url, headers=headers, **kwargs)


def make_user(email: str, role: str = "administrator", full_name: str = "Test User") -> None:
    db = get_session_factory()()
    try:
        db.add(
            User(
                full_name=full_name,
                email=email,
                password_hash=hash_password(PASSWORD),
                role=role,
                is_active=True,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
        )
        db.commit()
    finally:
        db.close()


def attendance_count() -> int:
    from app.models import AttendanceRecord

    db = get_session_factory()()
    try:
        return int(db.scalar(select(func.count()).select_from(AttendanceRecord)) or 0)
    finally:
        db.close()


@pytest.fixture
def admin(client):
    make_user("admin@example.com", "administrator", "Test Admin")
    response = login(client, "admin@example.com")
    assert response.status_code == 200, response.text
    return response.json()["user"]
