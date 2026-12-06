"""Read-only report of data that would violate the database uniqueness rules.

    python -m app.scripts.integrity_report [--db PATH]

Opens the SQLite file read-only. It never writes, merges, or deletes anything. Output contains
student numbers, e-mail addresses, and row ids only: no passwords, hashes, device keys, card
secrets or biometric data are selected. Exit status is 1 when something needs cleaning.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]

CHECKS = (
    (
        "Students sharing a student number (ignoring case and surrounding spaces)",
        "SELECT upper(trim(student_number)) AS k, group_concat(id) AS ids, COUNT(*) FROM students GROUP BY k HAVING COUNT(*) > 1",
    ),
    (
        "Students sharing an e-mail address (ignoring case and surrounding spaces)",
        "SELECT lower(trim(email)) AS k, group_concat(id) AS ids, COUNT(*) FROM students WHERE email IS NOT NULL AND trim(email) <> '' GROUP BY k HAVING COUNT(*) > 1",
    ),
    (
        "Students with more than one ACTIVE RFID card",
        "SELECT student_id AS k, group_concat(id) AS ids, COUNT(*) FROM rfid_cards WHERE is_active GROUP BY student_id HAVING COUNT(*) > 1",
    ),
    (
        "Students with more than one ACTIVE enrollment in the same course",
        "SELECT student_id || '/' || course_id AS k, group_concat(id) AS ids, COUNT(*) FROM enrollments WHERE is_active GROUP BY student_id, course_id HAVING COUNT(*) > 1",
    ),
    (
        "Students with a duplicated ACTIVE class membership",
        "SELECT student_id || '/' || school_class_id AS k, group_concat(id) AS ids, COUNT(*) FROM student_class_assignments WHERE is_active GROUP BY student_id, school_class_id HAVING COUNT(*) > 1",
    ),
    (
        "Students with two attendance rows in one session",
        "SELECT student_id || '/' || attendance_session_id AS k, group_concat(id) AS ids, COUNT(*) FROM attendance_records GROUP BY student_id, attendance_session_id HAVING COUNT(*) > 1",
    ),
)

COUNT_TABLES = ("users", "students", "rfid_cards", "enrollments", "attendance_records", "face_templates", "device_nodes")


def report(path: Path) -> int:
    if not path.exists():
        print(f"No database file at {path}")
        return 2
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        existing = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        version = db.execute("SELECT version_num FROM alembic_version").fetchone() if "alembic_version" in existing else None
        print(f"Database: {path}")
        print(f"Schema revision: {version[0] if version else 'none (not migrated)'}")
        print("Row counts: " + ", ".join(f"{t}={db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]}" for t in COUNT_TABLES if t in existing))
        problems = 0
        for title, sql in CHECKS:
            table = sql.split(" FROM ")[1].split()[0]
            if table not in existing:
                continue
            rows = db.execute(sql).fetchall()
            print(f"\n{title}: {len(rows)} group(s)")
            for key, ids, count in rows:
                print(f"  value={key!r} rows(id)={ids} count={count}")
            problems += len(rows)
        print("\nNo data was changed." + ("" if problems else " Nothing needs cleaning."))
        return 1 if problems else 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, help="SQLite file (default: from DATABASE_URL or ./data/attendance.db)")
    args = parser.parse_args(argv)
    if args.db:
        path = args.db.resolve()
    else:
        import os

        url = os.environ.get("DATABASE_URL", "sqlite:///./data/attendance.db")
        if not url.startswith("sqlite:///"):
            print("Only SQLite files are inspected here; use SQL against PostgreSQL.")
            return 2
        raw = Path(url[len("sqlite:///"):])
        path = (raw if raw.is_absolute() else BACKEND_ROOT / raw).resolve()
    return report(path)


if __name__ == "__main__":
    sys.exit(main())
