"""Safe backup and migration rehearsal for the SQLite database.

    python -m app.scripts.backup_db backup [DEST]        consistent copy, safe while the API is running
    python -m app.scripts.backup_db rehearse [DEST]      copy the database, then run alembic upgrade head ON THE COPY

The backup uses SQLite's online backup API, so it is consistent even when the API holds the
database open (a plain file copy of a WAL database can miss recent writes). The real database is
only ever read. Nothing here deletes or modifies it.

For PostgreSQL use pg_dump (see docs/production-readiness.md); this script does not handle it.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]


_SOURCE_OVERRIDE: Path | None = None


def _source() -> Path:
    if _SOURCE_OVERRIDE is not None:
        if not _SOURCE_OVERRIDE.exists():
            raise SystemExit(f"No database file at {_SOURCE_OVERRIDE}")
        return _SOURCE_OVERRIDE.resolve()
    from app.core.config import get_settings

    url = get_settings().database_url
    if not url.startswith("sqlite:///"):
        raise SystemExit("This helper only handles SQLite. Use pg_dump for PostgreSQL.")
    path = Path(url[len("sqlite:///"):])
    path = path if path.is_absolute() else (BACKEND_ROOT / path)
    if not path.exists():
        raise SystemExit(f"No database file at {path}")
    return path.resolve()


def backup(dest: Path | None) -> Path:
    source = _source()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = dest or (source.parent / "backups" / f"{source.stem}-{stamp}.db")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise SystemExit(f"{target} already exists. Choose another name; backups are never overwritten.")
    reader = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    writer = sqlite3.connect(target)
    try:
        reader.backup(writer)
    finally:
        writer.close()
        reader.close()
    check = sqlite3.connect(target)
    try:
        status = check.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        check.close()
    if status != "ok":
        raise SystemExit(f"Backup written to {target} but integrity_check said: {status}")
    os.chmod(target, 0o600)
    return target


def rehearse(dest: Path | None) -> int:
    from alembic import command
    from alembic.config import Config

    snapshot = backup(dest or Path(tempfile.mkdtemp(prefix="migration-rehearsal-")) / "copy.db")
    print(f"Working on a COPY: {snapshot}")
    os.environ["DATABASE_URL"] = f"sqlite:///{snapshot.as_posix()}"
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "app" / "db" / "migrations"))
    command.upgrade(config, "head")
    connection = sqlite3.connect(snapshot)
    try:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        problems = connection.execute("PRAGMA foreign_key_check").fetchall()
        counts = {name: connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in ("users", "students", "rfid_cards", "attendance_records", "face_templates")}
    finally:
        connection.close()
    print(f"Copy is now at {version}. Foreign-key problems: {len(problems)}. Row counts: {counts}")
    print("The real database was not changed. If this looks right, run: alembic upgrade head")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("backup", "rehearse"))
    parser.add_argument("dest", nargs="?", type=Path)
    parser.add_argument("--db", type=Path, help="SQLite file to read instead of DATABASE_URL (it is only read, never changed)")
    args = parser.parse_args(argv)
    global _SOURCE_OVERRIDE
    _SOURCE_OVERRIDE = args.db.resolve() if args.db else None
    if args.dest:
        args.dest = args.dest.resolve()
    os.chdir(BACKEND_ROOT)
    if args.command == "backup":
        print("Backup written:", backup(args.dest))
        return 0
    return rehearse(args.dest)


if __name__ == "__main__":
    raise SystemExit(main())
