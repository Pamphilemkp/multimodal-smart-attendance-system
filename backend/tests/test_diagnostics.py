"""Administrator diagnostics report only what was actually checked."""

from tests.conftest import PASSWORD, csrf_headers, login, make_user, post
from tests.test_system import _world


def test_diagnostics_is_admin_only_and_leaks_nothing(client, admin):
    _room, device = _world(client)
    report = client.get("/api/v1/system/diagnostics")
    assert report.status_code == 200, report.text
    body = report.json()
    text = report.text
    for secret in (device["api_key"], "api_key_hash", "password_hash", "encrypted_embedding", get_secret()):
        assert secret not in text
    checks = {item["name"]: item for item in body["checks"]}
    assert checks["Database connection"]["status"] == "ok"
    assert checks["Backend"]["status"] == "ok"
    # No alembic_version table in a create_all test database, so migrations must not claim ok.
    assert checks["Migrations"]["status"] == "warn"
    # No face has been enrolled, no physical device has called: these must not read as ready.
    assert checks["Enrolled face templates"]["status"] == "warn"
    assert checks["Physical terminals"]["status"] == "warn"
    assert body["database"]["foreign_keys"] is True
    assert body["database"]["missing_indexes"] == []
    assert body["demo"]["is_demo_database"] is False
    assert any("0.363" in warning for warning in body["warnings"])
    assert body["devices"][0]["device_id"] == "classroom-node-01"
    assert any(link["href"] == "/dev/simulate" for link in body["links"])


def get_secret():
    from app.core.config import get_settings

    return get_settings().jwt_secret


def test_diagnostics_refuses_lecturers_and_anonymous(client, admin):
    make_user("teacher@example.com", "teacher", "Teacher")
    assert client.post("/api/v1/auth/logout", headers=csrf_headers(client)).status_code == 200
    assert client.get("/api/v1/system/diagnostics").status_code == 401
    assert login(client, "teacher@example.com").status_code == 200
    assert client.get("/api/v1/system/diagnostics").status_code == 403


def test_physical_heartbeat_turns_the_terminal_check_ok(client, admin):
    _room, device = _world(client)
    assert client.post("/api/v1/device/heartbeat", headers={"X-Device-Key": device["api_key"]}).status_code == 200
    checks = {item["name"]: item for item in client.get("/api/v1/system/diagnostics").json()["checks"]}
    assert checks["Physical terminals"]["status"] == "ok"


def test_api_answers_carry_security_headers_and_no_stack_traces(client):
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    missing = client.get("/api/v1/no-such-route")
    assert missing.status_code == 404
    assert "Traceback" not in missing.text
