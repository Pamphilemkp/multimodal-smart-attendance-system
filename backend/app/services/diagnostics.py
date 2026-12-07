"""Administrator diagnostics. A subsystem is "ok" only when a check actually passed."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.result_codes import FAILURE_CODES
from app.core.timeutil import as_utc, utcnow
from app.db.session import get_engine
from app.models import (
    AppSetting,
    AttendanceRecord,
    AttendanceSession,
    DeviceEvent,
    DeviceNode,
    FaceTemplate,
    Student,
    VerificationSession,
)
from app.recognition.factory import get_recognition_adapter
from app.services.catalog import device_payload
from app.services.runtime import get_runtime

DEMO_FLAG = "demo_database"
DEMO_PREFIX = "DEMO-"

# Indexes that the database must hold to enforce the integrity rules itself.
REQUIRED_INDEXES = {
    "uq_attendance_student_session": "One attendance row per student and session",
    "uq_open_session_classroom": "One open session per room",
    "uq_open_session_class": "One open session per class",
    "uq_students_email_lower": "Unique student email (case-insensitive)",
    "uq_students_number_upper": "Unique student number (case-insensitive)",
    "uq_rfid_one_active_per_student": "One active RFID card per student",
    "uq_student_class_active": "One active class membership per student and class",
    "uq_enrollment_active_course": "One active enrollment per student and course",
    "uq_teacher_class_active": "One active lecturer assignment per class",
    "uq_teacher_course_active": "One active lecturer assignment per course and class",
}


def _check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def _alembic_head() -> str | None:
    try:
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "db" / "migrations"))
        return ScriptDirectory.from_config(config).get_current_head()
    except Exception:
        return None


def _migration_state(db: Session) -> dict:
    head = _alembic_head()
    try:
        # A savepoint, so a missing table cannot poison the surrounding PostgreSQL transaction.
        with db.begin_nested():
            current = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:
        current = None
    return {"current": current, "head": head, "up_to_date": bool(head and current == head)}


def _database_state(db: Session) -> dict:
    engine = get_engine()
    info: dict = {"dialect": engine.dialect.name, "connected": False}
    try:
        db.execute(text("SELECT 1"))
        info["connected"] = True
    except Exception:
        return info
    if engine.dialect.name == "sqlite":
        info["journal_mode"] = db.execute(text("PRAGMA journal_mode")).scalar()
        info["foreign_keys"] = bool(db.execute(text("PRAGMA foreign_keys")).scalar())
    else:
        info["foreign_keys"] = True  # PostgreSQL always enforces foreign keys
    names: set[str] = set()
    if engine.dialect.name == "sqlite":
        # SQLAlchemy cannot reflect expression indexes on SQLite, so ask the catalog directly.
        names = {row[0] for row in db.execute(text("SELECT name FROM sqlite_master WHERE type = 'index'"))}
    elif engine.dialect.name == "postgresql":
        names = {row[0] for row in db.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"))}
    else:
        inspector = inspect(engine)
        for table in inspector.get_table_names():
            for index in inspector.get_indexes(table):
                names.add(index["name"])
    info["missing_indexes"] = [
        {"name": name, "rule": rule} for name, rule in REQUIRED_INDEXES.items() if name not in names
    ]
    return info


def _demo_state(db: Session) -> dict:
    flag = db.scalar(select(AppSetting.value).where(AppSetting.key == DEMO_FLAG))
    demo_students = db.scalar(select(func.count()).select_from(Student).where(Student.student_number.like(f"{DEMO_PREFIX}%"))) or 0
    total_students = db.scalar(select(func.count()).select_from(Student)) or 0
    return {
        "is_demo_database": flag == "true",
        "demo_students": int(demo_students),
        "other_students": int(total_students) - int(demo_students),
        "message": (
            "This is the isolated demo database."
            if flag == "true"
            else "This database is not marked as demo. Demo data is created in a separate database (see docs/final-testing-guide.md)."
        ),
    }


def _config_warnings(settings, runtime, database: dict) -> list[str]:
    warnings: list[str] = []
    production = settings.environment.lower() == "production"
    if settings.dev_rfid_simulation and not production:
        warnings.append("DEV_RFID_SIMULATION is on. Keep it off on any shared or production server.")
    if settings.dev_rfid_simulation and production:
        warnings.append("DEV_RFID_SIMULATION is set but ignored because ENVIRONMENT=production.")
    if production and not settings.cookie_secure:
        warnings.append("COOKIE_SECURE is false in production. Serve over HTTPS and set COOKIE_SECURE=true.")
    if production and database.get("dialect") == "sqlite":
        warnings.append("SQLite is not recommended for several simultaneous terminals in production. Plan PostgreSQL.")
    if abs(runtime.sface_cosine_threshold - 0.363) < 1e-9:
        warnings.append(
            "The face threshold is 0.363, the OpenCV Zoo starting value. It has not been calibrated on this school's own consented photos."
        )
    if not settings.camera_allowed_hosts:
        warnings.append("CAMERA_ALLOWED_HOSTS is empty. Server-initiated capture URLs are not restricted to named hosts.")
    if database.get("missing_indexes"):
        warnings.append("Some database integrity indexes are missing. See the database section.")
    return warnings


def _devices(db: Session) -> list[dict]:
    rows = db.scalars(select(DeviceNode).order_by(DeviceNode.id)).all()
    items = []
    for row in rows:
        payload = device_payload(db, row)
        items.append(
            {
                "id": row.id,
                "device_id": row.device_id,
                "name": row.name,
                "device_mode": payload["device_mode"],
                "link_state": payload["link_state"],
                "is_active": row.is_active,
                "classroom_name": payload["classroom_name"],
                "school_class_code": payload["school_class_code"],
                "last_seen_at": row.last_seen_at,
                "last_heartbeat_at": row.last_heartbeat_at,
                "has_camera_url": bool(row.camera_capture_url),
            }
        )
    return items


def _recent_events(db: Session, limit: int = 10) -> tuple[list[dict], list[dict]]:
    events = db.scalars(select(DeviceEvent).order_by(DeviceEvent.id.desc()).limit(60)).all()
    names = {device.id: device.device_id for device in db.scalars(select(DeviceNode)).all()}
    packed = [
        {
            "id": event.id,
            "device_id": names.get(event.device_node_id),
            "event_type": event.event_type,
            "result_code": event.result_code,
            "created_at": event.created_at,
        }
        for event in events
    ]
    sessions = db.scalars(
        select(VerificationSession).where(VerificationSession.result_code.in_(FAILURE_CODES)).order_by(VerificationSession.id.desc()).limit(limit)
    ).all()
    rejected = [
        {"id": row.id, "device_id": names.get(row.device_node_id), "result_code": row.result_code, "created_at": row.created_at, "source": "verification"}
        for row in sessions
    ]
    rejected += [
        {"id": item["id"], "device_id": item["device_id"], "result_code": item["result_code"], "created_at": item["created_at"], "source": "scan"}
        for item in packed
        if item["result_code"] in FAILURE_CODES
    ]
    rejected.sort(key=lambda item: as_utc(item["created_at"]), reverse=True)
    return packed[:limit], rejected[:limit]


def collect(db: Session) -> dict:
    settings = get_settings()
    runtime = get_runtime(db)
    database = _database_state(db)
    migration = _migration_state(db)
    adapter = get_recognition_adapter().status()
    now = utcnow()
    since = now - timedelta(hours=24)
    devices = _devices(db)
    recent, rejected = _recent_events(db)

    attendance_24h = int(db.scalar(select(func.count()).select_from(AttendanceRecord).where(AttendanceRecord.created_at >= since)) or 0)
    open_sessions = int(db.scalar(select(func.count()).select_from(AttendanceSession).where(AttendanceSession.status == "open")) or 0)
    templates = int(db.scalar(select(func.count()).select_from(FaceTemplate).where(FaceTemplate.is_active.is_(True))) or 0)
    physical = [item for item in devices if item["device_mode"] == "physical" and item["is_active"]]
    physical_online = [item for item in physical if item["link_state"] == "online"]

    checks = [
        _check("Backend", "ok", "The API answered this request."),
        _check(
            "Database connection",
            "ok" if database["connected"] else "fail",
            f"{database['dialect']} reachable." if database["connected"] else "Could not run SELECT 1.",
        ),
        _check(
            "Migrations",
            "ok" if migration["up_to_date"] else "warn",
            f"At {migration['current']}." if migration["up_to_date"] else f"Database is at {migration['current']}, code expects {migration['head']}. Run alembic upgrade head.",
        ),
        _check(
            "Integrity indexes",
            "ok" if not database.get("missing_indexes") else "warn",
            "All required unique indexes exist." if not database.get("missing_indexes") else f"{len(database['missing_indexes'])} missing.",
        ),
        _check(
            "Face recognition",
            "ok" if adapter.operational else "fail",
            adapter.message,
        ),
        _check(
            "Enrolled face templates",
            "ok" if templates else "warn",
            f"{templates} active template(s)." if templates else "No student has a genuine face enrollment yet. Verification will reject every scan until one is enrolled.",
        ),
        _check(
            "Physical terminals",
            "ok" if physical_online else ("warn" if physical else "unknown"),
            f"{len(physical_online)} of {len(physical)} active physical device(s) seen inside the online window."
            if physical
            else "No physical device is registered. Nothing has been tested against hardware.",
        ),
        _check(
            "Laptop simulator",
            "ok" if settings.simulation_enabled else "off",
            "Enabled (DEV_RFID_SIMULATION=true)." if settings.simulation_enabled else "Disabled. Set DEV_RFID_SIMULATION=true and restart to use Local testing.",
        ),
        _check(
            "Open attendance session",
            "ok" if open_sessions else "info",
            f"{open_sessions} open." if open_sessions else "None open. Scans will return NO_ACTIVE_SESSION.",
        ),
    ]
    return {
        "generated_at": now,
        "environment": settings.environment,
        "checks": checks,
        "database": database,
        "migrations": migration,
        "recognition": {
            "adapter": adapter.adapter_name,
            "model": adapter.model_name,
            "models_installed": adapter.models_installed,
            "operational": adapter.operational,
            "message": adapter.message,
            "cosine_threshold": runtime.sface_cosine_threshold,
            "threshold_note": "Uncalibrated starting value" if abs(runtime.sface_cosine_threshold - 0.363) < 1e-9 else "Custom value",
            "active_templates": templates,
        },
        "demo": _demo_state(db),
        "devices": devices,
        "recent_events": recent,
        "recent_rejected": rejected,
        "attendance_last_24h": attendance_24h,
        "open_sessions": open_sessions,
        "warnings": _config_warnings(settings, runtime, database),
        "links": [
            {"label": "Students", "href": "/students"},
            {"label": "Academics", "href": "/academics"},
            {"label": "Courses and classes", "href": "/teaching"},
            {"label": "RFID cards", "href": "/rfid"},
            {"label": "Devices", "href": "/devices"},
            {"label": "Attendance sessions", "href": "/attendance"},
            {"label": "Local testing", "href": "/dev/simulate"},
            {"label": "Reports", "href": "/reports"},
        ],
    }
