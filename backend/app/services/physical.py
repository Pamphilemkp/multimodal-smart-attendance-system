"""Physical device log and readiness.

Everything here is read from rows the device flow already writes:
- ``device_events`` (one row per card tap, event_type ``rfid_scan`` for a real board and ``rfid_simulation`` for the laptop),
- ``audit_logs`` (action ``rfid.scan`` holds the normalized card UID and the student id when the card was known),
- ``verification_sessions`` (the final result after the photo: face verified, mismatch, ...).
No table is added. The UID of an unknown card is only available through the audit row.
"""

from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import as_utc, format_local, local_date, utcnow
from app.models import (
    AppSetting,
    AttendanceSession,
    AuditLog,
    DeviceEvent,
    DeviceNode,
    RFIDCard,
    Student,
    VerificationSession,
)
from app.services.catalog import device_payload
from app.services.listing import paginate_rows
from app.services.runtime import get_runtime

_EVENT_TYPES = {"physical": ["rfid_scan"], "simulation": ["rfid_simulation"], "all": ["rfid_scan", "rfid_simulation"]}
_SOURCE_NAME = {"rfid_scan": "physical", "rfid_simulation": "simulation"}
# Result codes that mean a photo reached the server and was looked at.
_PHOTO_CODES = {"FACE_VERIFIED", "FACE_MISMATCH", "NO_FACE_DETECTED", "MULTIPLE_FACES_DETECTED", "NO_FACE_TEMPLATE"}


def _display_from_json(raw: str | None) -> tuple[str | None, str | None]:
    if not raw:
        return None, None
    try:
        data = json.loads(raw)
    except ValueError:
        return None, None
    return data.get("display_message"), data.get("result_code")


def scan_log(db: Session, *, source: str, device_id: str | None, known: str | None, on_date, page: int, page_size: int) -> dict:
    runtime = get_runtime(db)
    zone = runtime.school_timezone
    types = _EVENT_TYPES.get(source, _EVENT_TYPES["physical"])
    stmt = (
        select(DeviceEvent, DeviceNode)
        .join(DeviceNode, DeviceNode.id == DeviceEvent.device_node_id)
        .where(DeviceEvent.event_type.in_(types))
        .order_by(DeviceEvent.id.desc())
    )
    if device_id:
        stmt = stmt.where(DeviceNode.device_id == device_id)
    if on_date is not None:
        # Compare in the school's local calendar: build the UTC window for that local day.
        from zoneinfo import ZoneInfo
        from datetime import datetime, time

        tz = ZoneInfo(zone)
        start = datetime.combine(on_date, time.min, tzinfo=tz)
        stmt = stmt.where(DeviceEvent.created_at >= start, DeviceEvent.created_at < start + timedelta(days=1))
    rows_all = None
    if known in {"known", "unknown"}:
        # Known/unknown is decided from the audit row, so it is filtered after loading that page window.
        rows_all = True
    rows, total, page, page_size, pages = paginate_rows(db, stmt, page, page_size)

    ids = [str(event.id) for event, _ in rows]
    audits = {}
    if ids:
        for audit in db.scalars(
            select(AuditLog).where(AuditLog.action == "rfid.scan", AuditLog.entity_type == "device_event", AuditLog.entity_id.in_(ids))
        ).all():
            audits[audit.entity_id] = audit.details or {}
    student_ids = {int(d["student_id"]) for d in audits.values() if d.get("student_id")}
    students = {s.id: s for s in db.scalars(select(Student).where(Student.id.in_(student_ids))).all()} if student_ids else {}

    sessions = {}
    if rows:
        node_ids = {device.id for _, device in rows}
        low = min(as_utc(event.created_at) for event, _ in rows) - timedelta(seconds=2)
        for sess in db.scalars(
            select(VerificationSession).where(
                VerificationSession.device_node_id.in_(node_ids), VerificationSession.rfid_scanned_at >= low
            )
        ).all():
            sessions[(sess.device_node_id, sess.card_uid, as_utc(sess.rfid_scanned_at))] = sess

    items = []
    for event, device in rows:
        details = audits.get(str(event.id), {})
        uid = details.get("card_uid")
        student = students.get(int(details["student_id"])) if details.get("student_id") else None
        is_known = student is not None
        # An inactive or unassigned card is reported as unknown by the device flow, so it is shown as unknown here too.
        message, code = _display_from_json(event.response_json)
        code = code or event.result_code
        if code == "STUDENT_NOT_FOUND":
            is_known = False
            student = None
        session = sessions.get((device.id, uid, as_utc(event.created_at))) if uid else None
        outcome_code = session.result_code if session is not None and session.result_code else code
        outcome_message = session.result_message if session is not None and session.result_message else message
        created = bool(session.attendance_created) if session is not None else False
        item = {
            "id": event.id,
            "scanned_at": as_utc(event.created_at),
            "scanned_at_local": format_local(event.created_at, zone),
            "source": _SOURCE_NAME.get(event.event_type, "physical"),
            "device_id": device.device_id,
            "device_name": device.name,
            "card_uid": uid,
            "known": is_known,
            "student_id": student.id if student else None,
            "student_number": student.student_number if student else None,
            "student_name": f"{student.first_name} {student.last_name}" if student else None,
            "result_code": outcome_code,
            "result_message": outcome_message,
            "first_answer": code,
            "attendance_created": created,
            "photo_received": bool(session is not None and session.result_code in _PHOTO_CODES),
        }
        items.append(item)
    if rows_all:
        want = known == "known"
        items = [item for item in items if item["known"] is want]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def summary(db: Session, source: str = "physical") -> dict:
    runtime = get_runtime(db)
    day = local_date(utcnow(), runtime.school_timezone)
    data = scan_log(db, source=source, device_id=None, known=None, on_date=day, page=1, page_size=200)
    items = data["items"]
    return {
        "date": day,
        "scans": data["total"],
        "known": sum(1 for i in items if i["known"]),
        "unknown": sum(1 for i in items if not i["known"]),
        "attendance_marked": sum(1 for i in items if i["attendance_created"]),
        "counted_scans": len(items),
    }


def store_device_status(db: Session, device_id: str, data: dict) -> None:
    """Keep the last self-report of a board. One small JSON row per device in app_settings (no schema change)."""
    key = f"device_status:{device_id}"[:80]
    payload = dict(data)
    payload["reported_at"] = utcnow().isoformat()
    text = json.dumps(payload, separators=(",", ":"))[:500]
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=text, updated_at=utcnow()))
    else:
        row.value = text
        row.updated_at = utcnow()
    db.commit()


def read_device_status(db: Session, device_id: str) -> dict | None:
    row = db.get(AppSetting, f"device_status:{device_id}"[:80])
    if row is None:
        return None
    try:
        data = json.loads(row.value)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


_ORDER = {"ok": 0, "unknown": 1, "warn": 2, "fail": 3}


def _worst(checks: list[dict]) -> str:
    return max((c["state"] for c in checks), key=lambda state: _ORDER.get(state, 1), default="unknown")


def _age_text(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 90:
        return f"{seconds} s ago"
    if seconds < 5400:
        return f"{seconds // 60} min ago"
    return f"{seconds // 3600} h ago"


def readiness(db: Session) -> list[dict]:
    """Per physical device: the Arduino (reader and screen) and the ESP32 (Wi-Fi and camera) judged separately.

    The server only ever talks to the ESP32. The Arduino is judged from what the ESP32 reports about it:
    the ESP32 counts the "HB" signals it gets from the Arduino and reports that age in its heartbeat.
    """
    runtime = get_runtime(db)
    now = utcnow()
    fresh = runtime.device_online_seconds
    out = []
    devices = db.scalars(select(DeviceNode).where(DeviceNode.is_active.is_(True)).order_by(DeviceNode.device_id)).all()
    for device in devices:
        payload = device_payload(db, device)
        if payload["device_mode"] != "physical":
            continue
        report = read_device_status(db, device.device_id) or {}
        beat = as_utc(device.last_heartbeat_at)
        seen = as_utc(device.last_seen_at)
        beat_age = (now - beat).total_seconds() if beat else None
        seen_age = (now - seen).total_seconds() if seen else None
        beat_fresh = beat_age is not None and beat_age <= fresh

        def check(key, label, state, detail):
            return {"key": key, "label": label, "state": state, "detail": detail}

        # ---- ESP32: Wi-Fi, server, camera -------------------------------------------------------
        esp = []
        if beat_age is None:
            esp.append(check("board", "Reaches the server (heartbeat)", "fail", "No heartbeat yet. Power the board and check Wi-Fi, server address and key in config.h."))
        elif beat_fresh:
            esp.append(check("board", "Reaches the server (heartbeat)", "ok", f"Last heartbeat {_age_text(beat_age)}"))
        else:
            esp.append(check("board", "Reaches the server (heartbeat)", "fail", f"Last heartbeat {_age_text(beat_age)}. Board off, Wi-Fi lost, or the server address changed."))
        if seen_age is None:
            esp.append(check("calls", "Device key accepted", "fail", "The server has never accepted a call with this device key."))
        elif seen_age <= fresh:
            esp.append(check("calls", "Device key accepted", "ok", f"Last call {_age_text(seen_age)}"))
        else:
            esp.append(check("calls", "Device key accepted", "warn", f"Last call {_age_text(seen_age)}"))
        cam = report.get("camera_ready")
        last_photo = db.scalar(
            select(func.max(VerificationSession.completed_at)).where(
                VerificationSession.device_node_id == device.id, VerificationSession.result_code.in_(_PHOTO_CODES)
            )
        )
        photo = as_utc(last_photo)
        if cam is False:
            esp.append(check("camera", "Camera started", "fail", "The board reports the camera failed to start. Check camera_pins.h, the camera ribbon and the PSRAM setting, then reset the board."))
        elif cam is True:
            esp.append(check("camera", "Camera started", "ok", "The board reports the camera is running."))
        else:
            esp.append(check("camera", "Camera started", "unknown", "Not reported (older firmware). Upload the current 2_ESP32_Attendance_App."))
        if photo is None:
            esp.append(check("photo", "Photo reached the server", "unknown", "Not yet. One registered card tap with an open lesson proves the whole camera path."))
        else:
            esp.append(check("photo", "Photo reached the server", "ok", f"Last photo {format_local(photo, runtime.school_timezone)}"))
        rssi = report.get("wifi_rssi")
        if rssi is not None:
            if rssi >= -67:
                esp.append(check("signal", "Wi-Fi signal", "ok", f"{rssi} dBm (good)"))
            elif rssi >= -80:
                esp.append(check("signal", "Wi-Fi signal", "warn", f"{rssi} dBm (weak). Move the router or the board closer."))
            else:
                esp.append(check("signal", "Wi-Fi signal", "fail", f"{rssi} dBm (very weak). Uploads will fail."))
        up = report.get("uptime_s")
        if up is not None and up < 90:
            esp.append(check("uptime", "Board just restarted", "warn", f"Up for {up} s. Wait a minute before the first tap."))

        # ---- Arduino: reader link, last tap ---------------------------------------------------------
        ard = []
        reported_at = None
        try:
            from datetime import datetime

            reported_at = as_utc(datetime.fromisoformat(report["reported_at"])) if report.get("reported_at") else None
        except (ValueError, TypeError):
            reported_at = None
        link_age = report.get("reader_link_age_s")
        if not beat_fresh:
            ard.append(check("link", "Talks to the ESP32 (2 wires)", "unknown", "Cannot tell while the ESP32 itself is offline."))
        elif link_age is None:
            ard.append(check("link", "Talks to the ESP32 (2 wires)", "unknown", "The ESP32 does not report this (older firmware). Upload the current programs on both boards."))
        elif link_age < 0:
            ard.append(check("link", "Talks to the ESP32 (2 wires)", "fail", "The ESP32 has never heard the Arduino. Check wires D3 to GPIO 1 and GPIO 2 to D2, the level converter and grounds, and that BENCH_FAKE_ESP32 is 0 on the Arduino."))
        elif link_age <= 15:
            ard.append(check("link", "Talks to the ESP32 (2 wires)", "ok", f"The ESP32 heard the Arduino {link_age} s before its last heartbeat."))
        else:
            ard.append(check("link", "Talks to the ESP32 (2 wires)", "fail", f"The ESP32 last heard the Arduino {link_age} s before its last heartbeat. Arduino unplugged, reset, or in bench mode."))
        last_tap = db.scalar(
            select(func.max(DeviceEvent.created_at)).where(DeviceEvent.device_node_id == device.id, DeviceEvent.event_type == "rfid_scan")
        )
        tap = as_utc(last_tap)
        if tap is None:
            ard.append(check("tap", "A card was read", "unknown", "No tap yet. Tap any card: the reader and the two wires are proven when it appears in the log below."))
        else:
            ard.append(check("tap", "A card was read", "ok", f"Last tap {format_local(tap, runtime.school_timezone)}"))
        if device.classroom_id:
            room_text = f"Room {payload['room_name']}" + (f", class {payload['school_class_code']}" if payload["school_class_code"] else "")
        server = [check("registered", "Registered in the dashboard", "ok", f"Device id {device.device_id}")]
        if device.classroom_id:
            server.append(check("room", "Assigned to a room and class", "ok", room_text))
        else:
            server.append(check("room", "Assigned to a room and class", "fail", "Choose a class for this device on the Devices page."))
        open_lessons = 0
        if device.classroom_id:
            open_lessons = int(
                db.scalar(
                    select(func.count()).select_from(AttendanceSession).where(
                        AttendanceSession.classroom_id == device.classroom_id, AttendanceSession.status == "open"
                    )
                )
                or 0
            )
        if open_lessons:
            server.append(check("lesson", "A lesson is open for this room", "ok", f"{open_lessons} open"))
        else:
            server.append(check("lesson", "A lesson is open for this room", "warn", "Open one under My classes, otherwise cards are refused with 'No open session'."))

        link_state = next((c["state"] for c in ard if c["key"] == "link"), "unknown")
        if beat_age is None:
            step = "The ESP32 has never reached the server. On the ESP32 Serial Monitor (115200) look for the Wi-Fi and HTTP lines; check WIFI_SSID, WIFI_PASSWORD, SERVER_BASE and DEVICE_API_KEY in config.h and that the server runs with --host 0.0.0.0."
        elif not beat_fresh:
            step = f"The ESP32 stopped talking {_age_text(beat_age)}. Check its power and USB cable, the Wi-Fi, and that the laptop address has not changed."
        elif link_state == "fail":
            step = "The ESP32 is online but hears nothing from the Arduino. Check the two wires and the level converter, that the Arduino is powered, and that BENCH_FAKE_ESP32 is 0 on the Arduino."
        elif cam is False:
            step = "The camera did not start. Check camera_pins.h, the camera ribbon and PSRAM, then reset the ESP32."
        elif not device.classroom_id:
            step = "Assign a class to this device on the Devices page."
        elif not open_lessons:
            step = "Both boards are fine. Open a lesson under My classes, then tap a registered card."
        elif photo is None:
            step = "Everything reports ready. Tap a registered card and look at the camera: the first photo proves the camera path."
        else:
            step = "Ready. Students can tap their cards."
        linked = all(c["state"] == "ok" for c in esp if c["key"] in {"board", "calls"}) and device.classroom_id is not None and link_state != "fail"
        out.append(
            {
                "device_id": device.device_id,
                "name": device.name,
                "classroom_name": payload["room_name"],
                "school_class_code": payload["school_class_code"],
                "link_state": payload["link_state"],
                "last_heartbeat_at": beat,
                "last_seen_at": seen,
                "status_reported_at": reported_at,
                "firmware": report.get("fw"),
                "ready_to_communicate": linked,
                "ready_for_attendance": linked and open_lessons > 0,
                "camera_proven": photo is not None,
                "next_step": step,
                "arduino": {"state": _worst(ard), "checks": ard},
                "esp32": {"state": _worst(esp), "checks": esp},
                "server": {"state": _worst(server), "checks": server},
                "checks": esp + ard + server,
            }
        )
    return out
