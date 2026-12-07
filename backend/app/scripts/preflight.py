"""Read-only go-live check. Run it on the server before connecting terminals.

    python -m app.scripts.preflight

It changes nothing. Each line is PASS, WARN or FAIL; exit status is 1 when any line is FAIL.
It checks configuration and the database, not the hardware: a passing preflight does not mean a
terminal works, only that the server is configured the way a production server must be.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def evaluate(settings, report: dict, photo_dir_writable: bool) -> list[tuple[str, str, str]]:
    """Pure function: turn settings plus the diagnostics report into (level, name, detail) rows."""
    rows: list[tuple[str, str, str]] = []
    production = settings.environment.lower() == "production"

    def add(ok: bool, name: str, good: str, bad: str, level: str = "FAIL") -> None:
        rows.append(("PASS" if ok else level, name, good if ok else bad))

    add(production, "ENVIRONMENT", "production", "Not production. Terminals would be using a development server.", "WARN")
    add(not settings.dev_rfid_simulation, "Laptop simulator", "off", "DEV_RFID_SIMULATION is on. Switch it off on the server that real terminals use.", "WARN")
    add(settings.cookie_secure, "COOKIE_SECURE", "true", "false. Browser sessions would travel without the Secure flag.", "FAIL" if production else "WARN")
    origins = settings.cors_origin_list
    plain = [item for item in origins if item.startswith("http://") and "localhost" not in item and "127.0.0.1" not in item]
    add(not plain, "CORS_ORIGINS", "no plain-http origins", f"plain http origins: {', '.join(plain)}", "FAIL" if production else "WARN")
    dialect = report["database"].get("dialect")
    add(dialect != "sqlite", "Database", f"{dialect}", "SQLite. Fine for one server and a few terminals; plan PostgreSQL for more.", "WARN")
    add(bool(report["database"].get("connected")), "Database connection", "reachable", "cannot run SELECT 1")
    add(bool(report["migrations"]["up_to_date"]), "Migrations", f"at {report['migrations']['current']}", f"database at {report['migrations']['current']}, code expects {report['migrations']['head']}. Back up, then run alembic upgrade head.")
    add(not report["database"].get("missing_indexes"), "Integrity indexes", "all present", f"missing: {report['database'].get('missing_indexes')}")
    add(bool(report["recognition"]["operational"]), "Face recognition", report["recognition"]["model"] or "ready", report["recognition"]["message"])
    add(report["recognition"]["active_templates"] > 0, "Enrolled faces", f"{report['recognition']['active_templates']} template(s)", "No enrolled face yet. Every scan will be rejected.", "WARN")
    add(abs(report["recognition"]["cosine_threshold"] - 0.363) > 1e-9, "Face threshold", "custom value", "0.363 is the uncalibrated library default. Measure it on consented photos from this school.", "WARN")
    add(photo_dir_writable, "Profile photo folder", "writable", "not writable. Photo previews will not be saved.", "WARN")
    physical = [item for item in report["devices"] if item["device_mode"] == "physical" and item["is_active"]]
    online = [item for item in physical if item["link_state"] == "online"]
    add(bool(physical), "Physical devices", f"{len(physical)} registered", "None registered yet. Create one on the Devices page.", "WARN")
    if physical:
        add(bool(online), "Terminal heartbeat", f"{len(online)} of {len(physical)} heard inside the online window", "No physical terminal has called the server recently.", "WARN")
    demo = report.get("demo") or {}
    add(not demo.get("is_demo_database"), "Demo data", "none", "This database is flagged as the demo database. Do not run production on it.")
    return rows


def main() -> int:
    from app.core.config import get_settings
    from app.db.session import get_session_factory
    from app.services import profile_photo
    from app.services.diagnostics import collect

    settings = get_settings()
    try:
        with get_session_factory()() as db:
            report = collect(db)
    except Exception as exc:  # noqa: BLE001 - an unmigrated or unreachable database is the finding
        print(f"FAIL  Database  cannot be read ({type(exc).__name__}). If it is an older database, back it up and run alembic upgrade head; otherwise check DATABASE_URL.")
        return 1
    directory = profile_photo._directory()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        writable = os.access(directory, os.W_OK)
    except OSError:
        writable = False
    rows = [row for row in evaluate(settings, report, writable) if row[2]]
    width = max(len(name) for _, name, _ in rows)
    for level, name, detail in rows:
        print(f"{level:<5} {name:<{width}}  {detail}")
    failures = [row for row in rows if row[0] == "FAIL"]
    warnings = [row for row in rows if row[0] == "WARN"]
    print(f"\n{len(failures)} FAIL, {len(warnings)} WARN. This checks the server only; it does not test any hardware.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    raise SystemExit(main())
