"""Demo database commands. The demo data lives in its own database file.

    python -m app.demo init           create (or top up) the demo database
    python -m app.demo status         show what the demo database holds
    python -m app.demo reset --yes    delete the demo database file and rebuild it

The real database is never opened by these commands. The demo URL comes from
DEMO_DATABASE_URL (default sqlite:///./data/demo.db). The commands refuse to run if
that URL points at the same database as the application's own DATABASE_URL.
To run the API against the demo data, start it with DATABASE_URL set to the demo URL
(see docs/final-testing-guide.md).
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DEMO_URL = "sqlite:///./data/demo.db"


def _sqlite_path(url: str) -> Path | None:
    if not url.startswith("sqlite:///"):
        return None
    raw = url[len("sqlite:///"):]
    path = Path(raw)
    return (BACKEND_ROOT / path).resolve() if not path.is_absolute() else path.resolve()


def _switch_to_demo(demo_url: str) -> str:
    """Point this process at the demo database. Returns the application's own database URL."""
    from app.core.config import get_settings

    own = get_settings().database_url
    own_path, demo_path = _sqlite_path(own), _sqlite_path(demo_url)
    if own == demo_url or (own_path is not None and own_path == demo_path):
        raise SystemExit("Refusing: DEMO_DATABASE_URL is the same database as DATABASE_URL. Choose a separate demo database.")
    os.environ["DATABASE_URL"] = demo_url
    get_settings.cache_clear()
    from app.db.session import reset_engine

    reset_engine()
    return own


def _upgrade(demo_url: str) -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "app" / "db" / "migrations"))
    command.upgrade(config, "head")


def _credentials_path() -> Path:
    override = os.environ.get("DEMO_CREDENTIALS_FILE")
    return Path(override) if override else BACKEND_ROOT / "data" / "demo-credentials.txt"


def _write_credentials(passwords: dict[str, str]) -> None:
    path = _credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["DEMO accounts for the isolated demo database. Fictional. Delete with the demo database.", ""]
    lines += [f"{email}  {password}" for email, password in passwords.items()]
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def cmd_init(demo_url: str) -> int:
    from app.core.config import get_settings

    if get_settings().environment.lower() == "production":
        print("Refusing: the demo dataset is never created when ENVIRONMENT=production.", file=sys.stderr)
        return 2
    _upgrade(demo_url)
    from app.db.session import get_session_factory
    from app.demo import dataset

    db = get_session_factory()()
    try:
        from sqlalchemy import select

        from app.models import User

        admin_exists = db.scalar(select(User.id).where(User.email == dataset.DEMO_ADMIN_EMAIL)) is not None
        lecturer_exists = db.scalar(select(User.id).where(User.email == dataset.LECTURERS[0][0])) is not None
        admin_password = None if admin_exists else (os.environ.get("DEMO_ADMIN_PASSWORD") or secrets.token_urlsafe(12))
        lecturer_password = None if lecturer_exists else (os.environ.get("DEMO_LECTURER_PASSWORD") or secrets.token_urlsafe(12))
        report = dataset.apply(db, admin_password=admin_password, lecturer_password=lecturer_password)
    finally:
        db.close()
    created_passwords: dict[str, str] = {}
    if admin_password and any("DEMO-admin" in item or dataset.DEMO_ADMIN_EMAIL in item for item in report.created):
        created_passwords[dataset.DEMO_ADMIN_EMAIL] = admin_password
    if lecturer_password:
        for email, _name in dataset.LECTURERS:
            if any(email in item for item in report.created):
                created_passwords[email] = lecturer_password
    if created_passwords:
        _write_credentials(created_passwords)
    print("Demo database:", demo_url)
    print("Summary:", report.summary())
    for label, items in (("Created", report.created), ("Already present", report.existing), ("Skipped", report.skipped), ("Errors", report.errors)):
        print(f"{label}: {len(items)}")
        for item in items[:60] if label != "Already present" else []:
            print("  -", item)
    if created_passwords:
        print(f"New demo logins were written to {_credentials_path()} (not printed here).")
    else:
        print("No new accounts were created. Existing passwords were not changed.")
    print("No face template, attendance session, or attendance row was created. Enroll faces through the app with consenting participants.")
    return 1 if report.errors else 0


def cmd_status(demo_url: str) -> int:
    path = _sqlite_path(demo_url)
    if path is not None and not path.exists():
        print(f"No demo database at {path}. Run: python -m app.demo init")
        return 1
    from sqlalchemy import func, select

    from app.db.session import get_session_factory
    from app.models import AppSetting, AttendanceRecord, Enrollment, FaceTemplate, RFIDCard, Student, User

    db = get_session_factory()()
    try:
        marker = db.scalar(select(AppSetting.value).where(AppSetting.key == "demo_database"))
        print("Demo database:", demo_url, "| marked as demo:", marker == "true")
        for label, model in (("students", Student), ("cards", RFIDCard), ("enrollments", Enrollment), ("users", User), ("face templates", FaceTemplate), ("attendance rows", AttendanceRecord)):
            print(f"  {label}: {db.scalar(select(func.count()).select_from(model))}")
    finally:
        db.close()
    return 0


def cmd_reset(demo_url: str, confirmed: bool) -> int:
    path = _sqlite_path(demo_url)
    if path is None:
        print("Reset deletes a SQLite demo file. For another database, drop and recreate it yourself.", file=sys.stderr)
        return 2
    if not confirmed:
        print(f"This deletes the demo database file {path} and everything in it. Re-run with --yes to confirm.")
        return 2
    if path.exists():
        import sqlite3

        connection = sqlite3.connect(path)
        try:
            marker = connection.execute("SELECT value FROM app_settings WHERE key = 'demo_database'").fetchone()
        except sqlite3.Error:
            marker = None
        finally:
            connection.close()
        if not marker or marker[0] != "true":
            print("Refusing: that file is not marked as a demo database, so it is kept. Nothing was deleted.", file=sys.stderr)
            return 2
        from app.db.session import reset_engine

        reset_engine()
        for suffix in ("", "-wal", "-shm", "-journal"):
            target = Path(str(path) + suffix)
            if target.exists():
                target.unlink()
        print(f"Deleted {path}")
    else:
        print("No demo database file existed.")
    credentials = _credentials_path()
    if credentials.exists():
        credentials.unlink()
    return cmd_init(demo_url)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.demo", description="Isolated demo database")
    parser.add_argument("command", choices=("init", "status", "reset"))
    parser.add_argument("--yes", action="store_true", help="confirm a reset")
    args = parser.parse_args(argv)
    os.chdir(BACKEND_ROOT)
    demo_url = os.environ.get("DEMO_DATABASE_URL", DEFAULT_DEMO_URL)
    _switch_to_demo(demo_url)
    if args.command == "init":
        return cmd_init(demo_url)
    if args.command == "status":
        return cmd_status(demo_url)
    return cmd_reset(demo_url, args.yes)


if __name__ == "__main__":
    raise SystemExit(main())
