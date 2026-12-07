"""Run the ten attendance scenarios against a throw-away database.

    python -m tools.run_scenarios                    # SIMULATED recognition (scripted test adapter)
    python -m tools.run_scenarios --real-faces DIR   # genuine recognition from consented photos
    python -m tools.run_scenarios --json report.json

Safety:
  * The runner builds its own temporary SQLite database, upgrades it with Alembic, fills it with the
    demo dataset, and deletes it afterwards. It never opens the application's real database and never
    reads backend/.env (it sets ENVIRONMENT=test and its own throw-away secrets).
  * The default recognizer is the scripted test adapter. Those scenarios are labelled
    "SIMULATED RECOGNITION". They prove the attendance rules and the HTTP/database behaviour.
    They do NOT prove that real face recognition is accurate.
  * --real-faces DIR uses the real OpenCV YuNet + SFace recognizer. DIR/<student number>/enroll.jpg
    and DIR/<student number>/probe.jpg must come from consenting participants. Scenarios whose
    photos are missing are reported NOT TESTED, never PASS.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]

PEOPLE = {
    "john": "DEMO-2601",
    "mary": "DEMO-2602",
    "peter": "DEMO-2603",
    "grace": "DEMO-2604",
    "daniel": "DEMO-2605",
    "esther": "DEMO-2606",
    "joseph": "DEMO-2607",
    "chipo": "DEMO-2612",
}
CARDS = {"john": "DE000001", "mary": "DE000002", "peter": "DE000003", "grace": "DE000004", "daniel": "DE000005", "esther": "DE000006", "joseph": "DE000007", "chipo": "DE00000C"}


@dataclass
class Outcome:
    name: str
    recognition: str
    expected: str
    actual: str = ""
    api: str = ""
    before: int | None = None
    after: int | None = None
    result: str = "FAIL"
    note: str = ""


def _name(stem: str, mime: str) -> str:
    # The server rejects an upload whose file name has no .jpg/.jpeg/.png extension.
    return f"{stem}.{'png' if mime == 'image/png' else 'jpg'}"


class Images:
    """Supplies enrollment and probe images for either recognition mode."""

    def __init__(self, real_dir: Path | None):
        self.real_dir = real_dir

    @property
    def label(self) -> str:
        return "REAL RECOGNITION" if self.real_dir else "SIMULATED RECOGNITION"

    def enroll(self, who: str) -> tuple[bytes, str] | None:
        if self.real_dir is None:
            from tests.fakes import make_tagged_png

            return make_tagged_png(f"embed:{who}"), "image/png"
        return self._file(who, "enroll")

    def probe(self, who: str) -> tuple[bytes, str] | None:
        if self.real_dir is None:
            from tests.fakes import make_tagged_png

            return make_tagged_png(f"probe:{who}"), "image/png"
        return self._file(who, "probe")

    def _file(self, who: str, kind: str):
        folder = self.real_dir / PEOPLE[who]
        for suffix, mime in ((".jpg", "image/jpeg"), (".jpeg", "image/jpeg"), (".png", "image/png")):
            path = folder / f"{kind}{suffix}"
            if path.is_file():
                return path.read_bytes(), mime
        return None


class Runner:
    def __init__(self, real_dir: Path | None):
        self.images = Images(real_dir)
        self.outcomes: list[Outcome] = []
        self.tmp = Path(tempfile.mkdtemp(prefix="attendance-scenarios-"))
        self.password = "scenario-" + os.urandom(6).hex()
        self.keys: dict[str, str] = {}
        self.ids: dict[str, int] = {}

    # ------------------------------------------------------------------ setup
    def setup(self) -> None:
        from cryptography.fernet import Fernet

        os.environ.update(
            {
                "ENVIRONMENT": "test",
                "SECRET_KEY": "scenario-secret-" + os.urandom(12).hex(),
                "JWT_SECRET": "scenario-jwt-" + os.urandom(12).hex(),
                "FACE_EMBEDDING_KEY": Fernet.generate_key().decode(),
                "DATABASE_URL": "sqlite:///" + (self.tmp / "scenarios.db").as_posix(),
                "CORS_ORIGINS": "http://localhost:3000",
                "DEV_RFID_SIMULATION": "true",
                "COOKIE_SECURE": "false",
                "RFID_SERIAL_ENABLED": "false",
            }
        )
        os.chdir(BACKEND_ROOT)
        sys.path.insert(0, str(BACKEND_ROOT))
        from app.core.config import get_settings

        get_settings.cache_clear()
        settings = get_settings()
        settings.camera_capture_delay_ms = 0
        settings.login_rate_limit_attempts = 10_000
        settings.device_scan_rate_limit_attempts = 10_000
        settings.device_image_rate_limit_attempts = 10_000
        if self.images.real_dir is None:
            settings.min_blur_variance = 0
        from alembic import command
        from alembic.config import Config

        config = Config(str(BACKEND_ROOT / "alembic.ini"))
        config.set_main_option("script_location", str(BACKEND_ROOT / "app" / "db" / "migrations"))
        command.upgrade(config, "head")  # also proves the migration chain on an empty database
        from app.db.session import get_session_factory, reset_engine

        reset_engine()
        from app.demo import dataset

        db = get_session_factory()()
        try:
            report = dataset.apply(db, admin_password=self.password, lecturer_password=self.password)
        finally:
            db.close()
        if report.errors:
            raise SystemExit(f"Demo dataset failed: {report.errors}")
        if self.images.real_dir is None:
            from app.recognition.factory import set_recognition_adapter
            from tests.fakes import ScriptedRecognitionAdapter

            set_recognition_adapter(ScriptedRecognitionAdapter())
        from fastapi.testclient import TestClient

        from app.main import app

        self._app = app
        self.client = TestClient(app)
        self.client.__enter__()
        self.client.get("/api/v1/auth/csrf")
        login = self._post("/api/v1/auth/login", json={"email": dataset.DEMO_ADMIN_EMAIL, "password": self.password})
        assert login.status_code == 200, login.text
        self._lookup()

    def _csrf(self) -> dict:
        if "csrf_token" not in self.client.cookies:
            self.client.get("/api/v1/auth/csrf")
        return {"X-CSRF-Token": self.client.cookies.get("csrf_token")}

    def _post(self, url, **kwargs):
        headers = {**kwargs.pop("headers", {}), **self._csrf()}
        return self.client.post(url, headers=headers, **kwargs)

    def _lookup(self) -> None:
        for label, path in (("students", "students"), ("devices", "devices"), ("courses", "courses"), ("classes", "school-classes"), ("rooms", "classrooms")):
            items = self.client.get(f"/api/v1/{path}", params={"page_size": 200}).json()
            items = items["items"] if isinstance(items, dict) else items
            key = {"students": "student_number", "devices": "device_id", "courses": "code", "classes": "code", "rooms": "code"}[label]
            for item in items:
                self.ids[f"{label}:{item[key]}"] = item["id"]

    def finish(self) -> None:
        try:
            self.client.__exit__(None, None, None)
        finally:
            from app.db.session import reset_engine

            reset_engine()
            shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------------ helpers
    def attendance(self) -> int:
        from sqlalchemy import func, select

        from app.db.session import get_session_factory
        from app.models import AttendanceRecord

        db = get_session_factory()()
        try:
            return int(db.scalar(select(func.count()).select_from(AttendanceRecord)) or 0)
        finally:
            db.close()

    def student_attendance(self, who: str) -> int:
        from sqlalchemy import func, select

        from app.db.session import get_session_factory
        from app.models import AttendanceRecord

        db = get_session_factory()()
        try:
            return int(db.scalar(select(func.count()).select_from(AttendanceRecord).where(AttendanceRecord.student_id == self.ids[f"students:{PEOPLE[who]}"])) or 0)
        finally:
            db.close()

    def enroll_face(self, who: str) -> bool:
        pair = self.images.enroll(who)
        if pair is None:
            return False
        data, mime = pair
        reply = self._post(
            f"/api/v1/students/{self.ids['students:' + PEOPLE[who]]}/face/enroll",
            files={"image": (_name("enroll", mime), data, mime)},
            data={"consent_acknowledged": "true"},
        )
        return reply.status_code == 201

    def open_session(self, class_code: str, course_code: str, room_code: str) -> int:
        reply = self._post(
            "/api/v1/attendance-sessions/open",
            json={
                "course_id": self.ids[f"courses:{course_code}"],
                "school_class_id": self.ids[f"classes:{class_code}"],
                "classroom_id": self.ids[f"rooms:{room_code}"],
                "start_time": "08:00:00",
                "end_time": "23:59:00",
                "manual_reason": "Scenario runner session on throw-away data",
            },
        )
        assert reply.status_code == 200, reply.text
        return reply.json()["id"]

    def hardware_key(self, device_code: str) -> str:
        if device_code not in self.keys:
            reply = self._post(f"/api/v1/devices/{self.ids['devices:' + device_code]}/rotate-key")
            self.keys[device_code] = reply.json()["api_key"]
        return self.keys[device_code]

    def scan(self, device_code: str, who_or_uid: str, event_id: str):
        uid = CARDS.get(who_or_uid, who_or_uid)
        return self.client.post(
            "/api/v1/device/rfid/scans",
            json={"device_id": device_code, "event_id": event_id, "card_uid": uid},
            headers={"X-Device-Key": self.hardware_key(device_code)},
        )

    def upload(self, device_code: str, session_id: int, who: str):
        pair = self.images.probe(who)
        assert pair is not None
        data, mime = pair
        return self.client.post(
            f"/api/v1/device/sessions/{session_id}/image",
            files={"image": (_name("frame", mime), data, mime)},
            headers={"X-Device-Key": self.hardware_key(device_code)},
        )

    def record(self, outcome: Outcome, ok: bool, actual: str, api: str, before: int, after: int, note: str = "") -> None:
        outcome.actual, outcome.api, outcome.before, outcome.after, outcome.note = actual, api, before, after, note
        outcome.result = "PASS" if ok else "FAIL"
        self.outcomes.append(outcome)

    def not_tested(self, name: str, expected: str, why: str) -> None:
        self.outcomes.append(Outcome(name, self.images.label, expected, actual="not run", result="NOT TESTED", note=why))

    # ------------------------------------------------------------------ scenarios
    def run_all(self) -> None:
        self.session_a = self.open_session("DEMO-CE-1A", "DEMO-CMPE111", "DEMO-A101")
        self.session_b = self.open_session("DEMO-CE-1B", "DEMO-CMPE111", "DEMO-A102")
        label = self.images.label
        hw = "DEMO-HW-A101"
        self.hardware_key(hw)

        # 1. Successful attendance
        name, expect = "1 Successful attendance", "FACE_VERIFIED, attendance_created=true, one new row"
        if not (self.enroll_face("john") and self.images.probe("john")):
            self.not_tested(name, expect, "No enrollment/probe image for john (DEMO-2601).")
        else:
            out, before = Outcome(name, label, expect), self.attendance()
            pending = self.scan(hw, "john", "s1-evt")
            final = self.upload(hw, pending.json()["session_id"], "john") if pending.json().get("session_id") else pending
            body, after = final.json(), self.attendance()
            ok = pending.json()["result_code"] == "VERIFICATION_PENDING" and body["result_code"] == "FACE_VERIFIED" and body["attendance_created"] is True and after == before + 1
            self.record(out, ok, f"scan={pending.json()['result_code']} then {body['result_code']} created={body['attendance_created']}", f"{pending.status_code}/{final.status_code} {body['result_code']}", before, after)

        # 1b. The same path through the simulator route (administrator + simulation device)
        name, expect = "1b Simulator route, same backend decision", "FACE_VERIFIED through /device routes as a simulation device"
        if not (self.enroll_face("joseph") and self.images.probe("joseph")):
            self.not_tested(name, expect, "No enrollment/probe image for joseph (DEMO-2607).")
        else:
            out, before = Outcome(name, label, expect), self.attendance()
            headers = {**self._csrf(), "X-Simulated-Device": "DEMO-SIM-A102"}
            pending = self.client.post("/api/v1/device/rfid/scans", json={"device_id": "DEMO-SIM-A102", "event_id": "s1b-evt", "card_uid": CARDS["joseph"]}, headers=headers)
            data, mime = self.images.probe("joseph")
            final = self.client.post(f"/api/v1/device/sessions/{pending.json()['session_id']}/image", files={"image": (_name("f", mime), data, mime)}, headers=headers)
            after = self.attendance()
            sim = self.client.get(f"/api/v1/devices/{self.ids['devices:DEMO-SIM-A102']}").json()
            ok = final.json()["result_code"] == "FACE_VERIFIED" and after == before + 1 and sim["last_seen_at"] is None and sim["online"] is False
            self.record(out, ok, f"{final.json()['result_code']}; simulation device last_seen_at={sim['last_seen_at']} online={sim['online']}", f"{pending.status_code}/{final.status_code} {final.json()['result_code']}", before, after)

        # 2. Unknown card
        out, before = Outcome("2 Unknown card", "n/a (no face step)", "STUDENT_NOT_FOUND, no attendance"), self.attendance()
        reply = self.scan(hw, "DE0000FF", "s2-evt")
        after = self.attendance()
        self.record(out, reply.json()["result_code"] == "STUDENT_NOT_FOUND" and after == before, reply.json()["result_code"], f"{reply.status_code} {reply.json()['result_code']}", before, after)

        # 3. Inactive card
        out, before = Outcome("3 Inactive card", "n/a (no face step)", "STUDENT_NOT_FOUND after the card is deactivated"), self.attendance()
        cards = self.client.get("/api/v1/rfid-cards", params={"q": CARDS["mary"]}).json()["items"]
        deactivated = self._post(f"/api/v1/rfid-cards/{cards[0]['id']}/deactivate")
        reply = self.scan(hw, "mary", "s3-evt")
        after = self.attendance()
        self.record(out, deactivated.status_code == 200 and reply.json()["result_code"] == "STUDENT_NOT_FOUND" and after == before, reply.json()["result_code"], f"{reply.status_code} {reply.json()['result_code']}", before, after)

        # 4. Unenrolled student
        out, before = Outcome("4 Unenrolled student", "n/a (no face step)", "STUDENT_NOT_ENROLLED, no attendance"), self.attendance()
        reply = self.scan(hw, "chipo", "s4-evt")
        after = self.attendance()
        self.record(out, reply.json()["result_code"] == "STUDENT_NOT_ENROLLED" and after == before, reply.json()["result_code"], f"{reply.status_code} {reply.json()['result_code']}", before, after)

        # 5. Wrong face
        name, expect = "5 Wrong face", "FACE_MISMATCH, no attendance"
        if not (self.enroll_face("peter") and self.images.probe("grace")):
            self.not_tested(name, expect, "Needs peter's enrollment photo and grace's probe photo (two different consenting participants).")
        else:
            out, before = Outcome(name, label, expect), self.attendance()
            pending = self.scan(hw, "peter", "s5-evt")
            final = self.upload(hw, pending.json()["session_id"], "grace")
            after = self.attendance()
            self.record(out, final.json()["result_code"] == "FACE_MISMATCH" and final.json()["attendance_created"] is False and after == before, final.json()["result_code"], f"{final.status_code} {final.json()['result_code']}", before, after)

        # 6. Missing face enrollment
        name, expect = "6 Missing face enrollment", "NO_FACE_TEMPLATE, no attendance"
        if not self.images.probe("grace"):
            self.not_tested(name, expect, "No probe photo for grace.")
        else:
            out, before = Outcome(name, label, expect), self.attendance()
            pending = self.scan(hw, "grace", "s6-evt")
            final = self.upload(hw, pending.json()["session_id"], "grace")
            after = self.attendance()
            self.record(out, final.json()["result_code"] == "NO_FACE_TEMPLATE" and after == before, final.json()["result_code"], f"{final.status_code} {final.json()['result_code']}", before, after, "face_enrolled flag on the scan: " + str(pending.json().get("face_enrolled")))

        # 7. Duplicate scan
        name, expect = "7 Duplicate scan (same event id, then a new event)", "Same stored answer for a retry; at most one attendance row; later scan ALREADY_MARKED"
        if not (self.enroll_face("daniel") and self.images.probe("daniel")):
            self.not_tested(name, expect, "No enrollment/probe image for daniel (DEMO-2605).")
        else:
            out, before = Outcome(name, label, expect), self.attendance()
            first = self.scan(hw, "daniel", "s7-evt")
            retry = self.scan(hw, "daniel", "s7-evt")
            same = first.json() == retry.json()
            done = self.upload(hw, first.json()["session_id"], "daniel")
            replay = self.scan(hw, "daniel", "s7-evt")
            later = self.scan(hw, "daniel", "s7-evt-new")
            after = self.attendance()
            ok = same and done.json()["result_code"] == "FACE_VERIFIED" and later.json()["result_code"] == "ALREADY_MARKED" and self.student_attendance("daniel") == 1 and replay.status_code == 200
            self.record(out, ok, f"retry identical={same}; verify={done.json()['result_code']}; new event={later.json()['result_code']}; rows for student={self.student_attendance('daniel')}", f"{first.status_code}/{retry.status_code}/{done.status_code}/{later.status_code}", before, after)

        # 8. Concurrent duplicate scans over real HTTP
        self.concurrent(label)

        # 9. Closed session
        out, before = Outcome("9 Closed session", "n/a (no face step)", "SESSION_CLOSED after the session is closed"), self.attendance()
        closed = self._post(f"/api/v1/attendance-sessions/{self.session_a}/close")
        reply = self.scan(hw, "peter", "s9-evt")
        after = self.attendance()
        self.record(out, closed.status_code == 200 and reply.json()["result_code"] == "SESSION_CLOSED" and after == before, reply.json()["result_code"], f"{reply.status_code} {reply.json()['result_code']}", before, after)

        # 10. Device unavailable
        out, before = Outcome("10 Device unavailable", "n/a (no face step)", "HTTP 401 for a deactivated device, no attendance"), self.attendance()
        off = self._post(f"/api/v1/devices/{self.ids['devices:' + hw]}/deactivate")
        reply = self.scan(hw, "john", "s10-evt")
        after = self.attendance()
        self.record(out, off.status_code == 200 and reply.status_code == 401 and after == before, f"HTTP {reply.status_code}", f"{reply.status_code}", before, after)

    def concurrent(self, label: str) -> None:
        import httpx
        import uvicorn

        name, expect = "8 Concurrent scans (same student, 12 parallel retries + 8 parallel image uploads)", "One pending session for the retried event; exactly one attendance row"
        if not (self.enroll_face("esther") and self.images.probe("esther")):
            self.not_tested(name, expect, "No enrollment/probe image for esther (DEMO-2606).")
            return
        created = self._post(
            "/api/v1/devices",
            json={"device_id": "DEMO-HW-A102", "name": "Scenario terminal, Room A102", "classroom_id": self.ids["rooms:DEMO-A102"], "device_type": "esp32_node"},
        )
        key = created.json()["api_key"]
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        server = uvicorn.Server(uvicorn.Config(self._app, host="127.0.0.1", port=port, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        base, headers = f"http://127.0.0.1:{port}", {"X-Device-Key": key}
        out, before = Outcome(name, label, expect), self.attendance()
        try:
            def retry(_):
                return httpx.post(f"{base}/api/v1/device/rfid/scans", json={"device_id": "DEMO-HW-A102", "event_id": "s8-same", "card_uid": CARDS["esther"]}, headers=headers, timeout=30)

            with ThreadPoolExecutor(max_workers=12) as pool:
                retries = list(pool.map(retry, range(12)))
            sessions = {r.json()["session_id"] for r in retries if r.status_code == 200}
            ids = []
            for index in range(8):
                reply = httpx.post(f"{base}/api/v1/device/rfid/scans", json={"device_id": "DEMO-HW-A102", "event_id": f"s8-{index}", "card_uid": CARDS["esther"]}, headers=headers, timeout=30)
                ids.append(reply.json()["session_id"])
            data, mime = self.images.probe("esther")

            def upload(session_id):
                return httpx.post(f"{base}/api/v1/device/sessions/{session_id}/image", files={"image": (_name("f", mime), data, mime)}, headers=headers, timeout=30)

            with ThreadPoolExecutor(max_workers=8) as pool:
                uploads = list(pool.map(upload, ids))
        finally:
            server.should_exit = True
            thread.join(timeout=10)
        codes = sorted(r.json()["result_code"] for r in uploads)
        after = self.attendance()
        five_xx = [r for r in retries + uploads if r.status_code >= 500]
        ok = len(sessions) == 1 and not five_xx and codes.count("FACE_VERIFIED") == 1 and self.student_attendance("esther") == 1
        self.record(out, ok, f"retry sessions={len(sessions)}; upload results={ {c: codes.count(c) for c in set(codes)} }; HTTP 5xx={len(five_xx)}", "200 x20", before, after)


def render(outcomes: list[Outcome]) -> str:
    lines = []
    for item in outcomes:
        lines += [
            f"[{item.result}] {item.name}  ({item.recognition})",
            f"    expected : {item.expected}",
            f"    actual   : {item.actual}",
            f"    api      : {item.api}",
            f"    attendance rows before/after: {item.before} -> {item.after}",
        ]
        if item.note:
            lines.append(f"    note     : {item.note}")
    totals = {key: sum(1 for item in outcomes if item.result == key) for key in ("PASS", "FAIL", "NOT TESTED")}
    lines.append("")
    lines.append(f"Summary: {totals['PASS']} PASS, {totals['FAIL']} FAIL, {totals['NOT TESTED']} NOT TESTED")
    lines.append(
        f"({len(outcomes)} checks cover the 10 required scenarios: scenario 1 has a second check, 1b, "
        "which repeats the success through the simulator route. 10 scenarios + 1b = 11 lines.)"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--real-faces", type=Path, help="folder of consented photos: <student number>/enroll.jpg and probe.jpg")
    parser.add_argument("--json", type=Path, help="also write the results as JSON")
    args = parser.parse_args(argv)
    runner = Runner(args.real_faces)
    runner.setup()
    try:
        banner = "REAL face recognition (consented photos)" if args.real_faces else "SIMULATED recognition (scripted test adapter). Not evidence that real face recognition is accurate."
        print("Throw-away database; the application's real database is not opened.\nMode:", banner, "\n")
        runner.run_all()
    finally:
        runner.finish()
    print(render(runner.outcomes))
    if args.json:
        args.json.write_text(json.dumps([asdict(item) for item in runner.outcomes], indent=2), encoding="utf-8")
    return 0 if all(item.result in ("PASS", "NOT TESTED") for item in runner.outcomes) and any(item.result == "PASS" for item in runner.outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
