from types import SimpleNamespace

from app.scripts.preflight import evaluate


def _report(**over):
    base = {
        "database": {"dialect": "postgresql", "connected": True, "missing_indexes": []},
        "migrations": {"up_to_date": True, "current": "0010", "head": "0010"},
        "recognition": {"operational": True, "model": "SFace", "message": "ok", "active_templates": 3, "cosine_threshold": 0.4},
        "devices": [{"device_mode": "physical", "is_active": True, "link_state": "online"}],
        "demo": {"is_demo_database": False},
    }
    base.update(over)
    return base


def _settings(**over):
    base = dict(environment="production", dev_rfid_simulation=False, cookie_secure=True, cors_origin_list=["https://attendance.example.org"], camera_allowed_hosts="")
    base.update(over)
    return SimpleNamespace(**base)


def test_a_correctly_configured_production_server_has_no_failures():
    rows = evaluate(_settings(), _report(), True)
    assert [row for row in rows if row[0] == "FAIL"] == []
    assert not [row for row in rows if row[0] == "WARN"]


def test_insecure_production_settings_fail():
    rows = evaluate(_settings(cookie_secure=False, cors_origin_list=["http://attendance.school.lan"]), _report(migrations={"up_to_date": False, "current": "0009", "head": "0010"}, demo={"is_demo_database": True}), True)
    failed = {name for level, name, _ in rows if level == "FAIL"}
    assert {"COOKIE_SECURE", "CORS_ORIGINS", "Migrations", "Demo data"} <= failed


def test_development_is_only_a_warning_and_uncalibrated_threshold_is_flagged():
    rows = evaluate(_settings(environment="development", cookie_secure=False), _report(recognition={"operational": True, "model": "SFace", "message": "", "active_templates": 0, "cosine_threshold": 0.363}), True)
    levels = {name: level for level, name, _ in rows}
    assert levels["ENVIRONMENT"] == "WARN" and levels["Face threshold"] == "WARN" and levels["Enrolled faces"] == "WARN"
