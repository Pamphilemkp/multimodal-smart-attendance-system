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


def readiness(db: Session) -> list[dict]:
    """Per physical device: can this board talk to the server, and can it take attendance right now."""
    runtime = get_runtime(db)
    now = utcnow()
    out = []
    devices = db.scalars(select(DeviceNode).where(DeviceNode.is_active.is_(True)).order_by(DeviceNode.device_id)).all()
    for device in devices:
        payload = device_payload(db, device)
        if payload["device_mode"] != "physical":
            continue
        fresh_window = runtime.device_online_seconds
        beat = as_utc(device.last_heartbeat_at)
        seen = as_utc(device.last_seen_at)
        beat_age = (now - beat).total_seconds() if beat else None
        seen_age = (now - seen).total_seconds() if seen else None
        checks = []

        def add(key, label, state, detail):
            checks.append({"key": key, "label": label, "state": state, "detail": detail})

        add("registered", "Registered in the dashboard", "ok", f"Device id {device.device_id}")
        if device.classroom_id:
            add("room", "Assigned to a room and class", "ok", f"Room {payload['room_name']}" + (f", class {payload['school_class_code']}" if payload["school_class_code"] else ""))
        else:
            add("room", "Assigned to a room and class", "fail", "Choose a class for this device on the Devices page.")
        if beat_age is None:
            add("board", "ESP32 board reaches the server", "fail", "No heartbeat yet. Power the board, check Wi-Fi and config.h.")
        elif beat_age <= fresh_window:
            add("board", "ESP32 board reaches the server", "ok", f"Heartbeat {int(beat_age)} s ago")
        else:
            add("board", "ESP32 board reaches the server", "fail", f"Last heartbeat {int(beat_age // 60)} min ago. Board off, Wi-Fi lost or server address changed.")
        if seen_age is None:
            add("calls", "Device calls accepted", "fail", "The server has never received a call with this device key.")
        elif seen_age <= fresh_window:
            add("calls", "Device calls accepted", "ok", f"Last call {int(seen_age)} s ago")
        else:
            add("calls", "Device calls accepted", "warn", f"Last call {int(seen_age // 60)} min ago")
        last_photo = db.scalar(
            select(func.max(VerificationSession.completed_at)).where(
                VerificationSession.device_node_id == device.id, VerificationSession.result_code.in_(_PHOTO_CODES)
            )
        )
        photo = as_utc(last_photo)
        if photo is None:
            # The firmware does not report the camera in the heartbeat, so the server only learns about the camera from a photo.
            add("camera", "Camera sent a photo", "unknown", "Not proven yet. Do one registered card tap with an open lesson: the first photo proves the camera.")
        else:
            add("camera", "Camera sent a photo", "ok", f"Last photo {format_local(photo, runtime.school_timezone)}")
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
            add("lesson", "A lesson is open for this room", "ok", f"{open_lessons} open")
        else:
            add("lesson", "A lesson is open for this room", "warn", "Open one under My classes, otherwise cards are refused with 'No open session'.")
        linked = all(c["state"] == "ok" for c in checks if c["key"] in {"registered", "room", "board", "calls"})
        out.append(
            {
                "device_id": device.device_id,
                "name": device.name,
                "classroom_name": payload["room_name"],
                "school_class_code": payload["school_class_code"],
                "link_state": payload["link_state"],
                "last_heartbeat_at": beat,
                "last_seen_at": seen,
                "ready_to_communicate": linked,
                "ready_for_attendance": linked and open_lessons > 0,
                "camera_proven": photo is not None,
                "checks": checks,
            }
        )
    return out
