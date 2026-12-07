"""API server for the browser end-to-end run. TEST ONLY.

    python -m tools.e2e_server --port 8000 --db /path/to/e2e.db

Starts the real FastAPI app on a throw-away database filled with the demo dataset, with the
demo administrator's password taken from E2E_ADMIN_PASSWORD. Because a headless browser has no
real face, the recognizer is a scripted test double:

  * a browser camera frame carries no tag, so it is treated as the face "webcam";
  * a student enrolled with the token "webcam" matches it; any other enrolled student does not;
  * a student with no enrolled face has no template.

That is a SIMULATED recognition result. It exercises the browser, the proxy, the device routes,
and the database. It says nothing about real face accuracy. This tool refuses to run unless
ENVIRONMENT is test and it never reads backend/.env.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get("ENVIRONMENT", "test") != "test":
        raise SystemExit("tools.e2e_server only runs with ENVIRONMENT=test")
    from cryptography.fernet import Fernet

    os.environ.update(
        {
            "ENVIRONMENT": "test",
            "SECRET_KEY": "e2e-secret-" + os.urandom(12).hex(),
            "JWT_SECRET": "e2e-jwt-" + os.urandom(12).hex(),
            "FACE_EMBEDDING_KEY": Fernet.generate_key().decode(),
            "DATABASE_URL": "sqlite:///" + args.db.resolve().as_posix(),
            "CORS_ORIGINS": "http://localhost:3000",
            "DEV_RFID_SIMULATION": "true",
            "COOKIE_SECURE": "false",
            "LOGIN_RATE_LIMIT_ATTEMPTS": "10000",
            "DEVICE_SCAN_RATE_LIMIT_ATTEMPTS": "10000",
            "DEVICE_IMAGE_RATE_LIMIT_ATTEMPTS": "10000",
            "CAMERA_CAPTURE_DELAY_MS": "0",
            "AUTO_TIMETABLE_SESSIONS": "false",
        }
    )
    os.chdir(BACKEND_ROOT)
    sys.path.insert(0, str(BACKEND_ROOT))
    password = os.environ.get("E2E_ADMIN_PASSWORD", "")
    if len(password) < 12:
        raise SystemExit("Set E2E_ADMIN_PASSWORD (12+ characters)")
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "app" / "db" / "migrations"))
    command.upgrade(config, "head")
    from app.db.session import get_session_factory
    from app.demo import dataset

    db = get_session_factory()()
    try:
        report = dataset.apply(db, admin_password=password, lecturer_password=password)
    finally:
        db.close()
    if report.errors:
        raise SystemExit(f"demo dataset failed: {report.errors}")

    from app.recognition.factory import set_recognition_adapter
    from tests.fakes import ScriptedRecognitionAdapter
    from app.recognition.base import FaceRead

    class BrowserFrameAdapter(ScriptedRecognitionAdapter):
        def verify(self, image_bgr, templates, threshold, min_face_size, min_blur_variance):
            from tests.fakes import read_tag

            if read_tag(image_bgr) is not None:
                return super().verify(image_bgr, templates, threshold, min_face_size, min_blur_variance)
            compared = [item.template_id for item in templates]
            if not templates:
                return FaceRead(status="no_template", message="No enrolled face", face_count=1, compared_template_ids=compared)
            if any(item.embedding == b"webcam" for item in templates):
                return FaceRead(status="match", message="Attendance OK", score=0.9, face_count=1, compared_template_ids=compared)
            return FaceRead(status="mismatch", message="Face mismatch", score=0.05, face_count=1, compared_template_ids=compared)

    set_recognition_adapter(BrowserFrameAdapter())
    # Pre-enroll two demo students through the real enrollment service (SIMULATED templates):
    # John matches the browser frame, Mary does not, Peter has no template at all.
    from sqlalchemy import select

    from app.models import Student, User
    from app.services.face_service import enroll_face
    from tests.fakes import make_tagged_png

    db = get_session_factory()()
    try:
        admin = db.scalar(select(User).where(User.email == dataset.DEMO_ADMIN_EMAIL))
        for number, token in (("DEMO-2601", "webcam"), ("DEMO-2602", "other")):
            student = db.scalar(select(Student).where(Student.student_number == number))
            enroll_face(db, student.id, make_tagged_png(f"embed:{token}"), "enroll.png", "image/png", True, admin.id)
    finally:
        db.close()
    import uvicorn

    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
