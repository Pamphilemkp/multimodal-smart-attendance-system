"""Demo dataset, its isolated database commands, and the scenario runner."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from cryptography.fernet import Fernet

BACKEND = Path(__file__).resolve().parents[1]


def _env(tmp_path: Path, **extra) -> dict:
    env = {key: value for key, value in os.environ.items() if key not in {"DATABASE_URL", "DEMO_DATABASE_URL"}}
    env.update(
        {
            "ENVIRONMENT": "development",
            "SECRET_KEY": "demo-test-secret-key-0123456789abc",
            "JWT_SECRET": "demo-test-jwt-secret-0123456789abc",
            "FACE_EMBEDDING_KEY": Fernet.generate_key().decode(),
            "CORS_ORIGINS": "http://localhost:3000",
            "DATABASE_URL": "sqlite:///" + (tmp_path / "real.db").as_posix(),
            "DEMO_DATABASE_URL": "sqlite:///" + (tmp_path / "demo.db").as_posix(),
            "PYTHONWARNINGS": "ignore",
            "DEMO_CREDENTIALS_FILE": (tmp_path / "demo-credentials.txt").as_posix(),
        }
    )
    env.update(extra)
    return env


def _run(args: list[str], env: dict) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-W", "ignore", *args], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=240)


def _count(path: Path, table: str, where: str = "1=1") -> int:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]
    finally:
        connection.close()


def test_demo_init_is_isolated_idempotent_and_fictional(tmp_path):
    env = _env(tmp_path)
    first = _run(["-m", "app.demo", "init"], env)
    assert first.returncode == 0, first.stdout + first.stderr
    demo = tmp_path / "demo.db"
    assert demo.exists()
    assert not (tmp_path / "real.db").exists(), "the real database must never be opened or created"
    assert _count(demo, "academic_units") >= 2
    assert _count(demo, "departments") >= 3
    assert _count(demo, "programs") >= 3
    assert _count(demo, "students") >= 10
    assert _count(demo, "users", "role = 'teacher'") >= 3
    assert _count(demo, "device_nodes") >= 3
    assert _count(demo, "students", "student_number NOT LIKE 'DEMO-%'") == 0
    assert _count(demo, "students", "email NOT LIKE '%@example.com'") == 0
    assert _count(demo, "users", "email NOT LIKE '%@example.com'") == 0
    # No fabricated biometrics and no pre-made attendance.
    assert _count(demo, "face_templates") == 0
    assert _count(demo, "attendance_records") == 0
    assert _count(demo, "attendance_sessions") == 0
    assert _count(demo, "app_settings", "key = 'demo_database' AND value = 'true'") == 1
    before = sqlite3.connect(demo).execute("SELECT password_hash FROM users WHERE email = 'demo.admin@example.com'").fetchone()[0]

    second = _run(["-m", "app.demo", "init"], env)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "'created': 0" in second.stdout, second.stdout
    assert _count(demo, "students") == 12
    after = sqlite3.connect(demo).execute("SELECT password_hash FROM users WHERE email = 'demo.admin@example.com'").fetchone()[0]
    assert before == after, "re-running must not reset a password"
    assert "not printed here" in first.stdout
    assert (tmp_path / "demo-credentials.txt").exists(), "credentials go to the temp folder, never to backend/data"


def test_demo_commands_refuse_the_real_database(tmp_path):
    env = _env(tmp_path, DEMO_DATABASE_URL="sqlite:///" + (tmp_path / "real.db").as_posix())
    result = _run(["-m", "app.demo", "init"], env)
    assert result.returncode != 0
    assert "same database" in (result.stdout + result.stderr)
    assert not (tmp_path / "real.db").exists()


def test_demo_reset_needs_confirmation_and_only_touches_a_marked_demo_file(tmp_path):
    env = _env(tmp_path)
    assert _run(["-m", "app.demo", "init"], env).returncode == 0
    unconfirmed = _run(["-m", "app.demo", "reset"], env)
    assert unconfirmed.returncode != 0
    assert _count(tmp_path / "demo.db", "students") == 12
    # Remove the marker: the file now looks like real data and must be kept.
    connection = sqlite3.connect(tmp_path / "demo.db")
    connection.execute("DELETE FROM app_settings WHERE key = 'demo_database'")
    connection.commit()
    connection.close()
    refused = _run(["-m", "app.demo", "reset", "--yes"], env)
    assert refused.returncode != 0
    assert "not marked as a demo database" in (refused.stdout + refused.stderr)
    assert _count(tmp_path / "demo.db", "students") == 12
    # Put the marker back: the confirmed reset now rebuilds the demo data.
    connection = sqlite3.connect(tmp_path / "demo.db")
    connection.execute("INSERT INTO app_settings(key, value, updated_at) VALUES ('demo_database', 'true', '2024-01-01')")
    connection.commit()
    connection.close()
    done = _run(["-m", "app.demo", "reset", "--yes"], env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert _count(tmp_path / "demo.db", "students") == 12


def test_demo_init_refused_in_production(tmp_path):
    result = _run(["-m", "app.demo", "init"], _env(tmp_path, ENVIRONMENT="production"))
    assert result.returncode != 0
    assert not (tmp_path / "demo.db").exists()


def test_scenario_runner_passes_all_scenarios_with_simulated_recognition(tmp_path):
    result = _run(["-m", "tools.run_scenarios", "--json", str(tmp_path / "out.json")], _env(tmp_path))
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-2000:]
    assert "0 FAIL" in result.stdout and "0 NOT TESTED" in result.stdout
    assert "SIMULATED RECOGNITION" in result.stdout
    assert "not evidence that real face recognition is accurate" in result.stdout.lower()
    assert not (tmp_path / "real.db").exists(), "the runner must not open the configured database"


def test_backup_and_rehearsal_work_on_a_copy_and_leave_the_original_untouched(tmp_path):
    import sqlite3

    source = tmp_path / "legacy.db"
    env = {**os.environ, "ENVIRONMENT": "test", "DATABASE_URL": f"sqlite:///{source}"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0007_device_mode"], cwd=BACKEND, env=env, check=True, capture_output=True)
    with sqlite3.connect(source) as db:
        for number, email in (("B1", "dup@x.com"), ("B2", "DUP@x.com"), ("B3", None)):
            db.execute("INSERT INTO students (student_number, first_name, last_name, class_name, email, is_active, created_at, updated_at) VALUES (?, 'A', 'B', 'Y', ?, 1, datetime('now'), datetime('now'))", (number, email))
    version_before = sqlite3.connect(source).execute("SELECT version_num FROM alembic_version").fetchone()
    result = subprocess.run([sys.executable, "-m", "app.scripts.backup_db", "rehearse", "--db", str(source)], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "SKIPPED uq_students_email_lower" in result.stdout, "duplicate emails must be reported, not silently deleted"
    assert "'students': 3" in result.stdout and "Foreign-key problems: 0" in result.stdout
    assert sqlite3.connect(source).execute("SELECT version_num FROM alembic_version").fetchone() == version_before
    assert sqlite3.connect(source).execute("SELECT COUNT(*) FROM students").fetchone() == (3,)


def test_backup_verify_and_restore_round_trip(tmp_path):
    source = tmp_path / "live.db"
    env = {**os.environ, "ENVIRONMENT": "test", "DATABASE_URL": f"sqlite:///{source}"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True, capture_output=True)
    with sqlite3.connect(source) as db:
        db.execute("INSERT INTO students (student_number, first_name, last_name, class_name, is_active, created_at, updated_at) VALUES ('R1','A','B','Y',1,datetime('now'),datetime('now'))")
    backup_file = tmp_path / "b.db"
    made = subprocess.run([sys.executable, "-m", "app.scripts.backup_db", "backup", str(backup_file), "--db", str(source)], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert made.returncode == 0, made.stderr
    checked = subprocess.run([sys.executable, "-m", "app.scripts.backup_db", "verify", str(backup_file)], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert checked.returncode == 0 and "integrity_check=ok" in checked.stdout and "students=1" in checked.stdout
    # Disaster: the live database loses its data.
    with sqlite3.connect(source) as db:
        db.execute("DELETE FROM students")
    refused = subprocess.run([sys.executable, "-m", "app.scripts.backup_db", "restore", str(backup_file), "--db", str(source)], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert refused.returncode == 1 and sqlite3.connect(source).execute("SELECT COUNT(*) FROM students").fetchone() == (0,), "no overwrite without confirmation"
    done = subprocess.run([sys.executable, "-m", "app.scripts.backup_db", "restore", str(backup_file), "--db", str(source), "--confirm-overwrite"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert sqlite3.connect(source).execute("SELECT student_number FROM students").fetchall() == [("R1",)]
    assert list(tmp_path.glob("live.db.before-restore-*")), "the replaced database is kept aside"
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"not a database" * 100)
    bad = subprocess.run([sys.executable, "-m", "app.scripts.backup_db", "restore", str(broken), "--db", str(source), "--confirm-overwrite"], cwd=BACKEND, env=env, capture_output=True, text=True)
    assert bad.returncode == 1 and sqlite3.connect(source).execute("SELECT COUNT(*) FROM students").fetchone() == (1,)
