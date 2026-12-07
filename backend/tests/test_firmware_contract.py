"""The HTTP calls hardware/esp32-controller/controller.ino makes, rebuilt byte for byte.

The firmware has not been compiled or run on a board. These tests prove that the requests it is
written to send are accepted by the real backend and answered the way the firmware expects. They
do not prove the firmware compiles or that the boards behave.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from tests.conftest import attendance_count, post
from tests.factories import open_manual_session
from tests.fakes import make_tagged_png
from tests.test_system import _card, _enroll, _student, _world

FIRMWARE_DIR = Path(__file__).resolve().parents[2] / "hardware" / "esp32-controller"
FIRMWARE = (Path(__file__).resolve().parents[2] / "hardware" / "esp32-controller" / "controller.ino").read_text(encoding="utf-8")
BOUNDARY = "----attendanceFrame7a1c"


def _multipart(frame: bytes) -> bytes:
    head = f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="image"; filename="frame.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'
    tail = f"\r\n--{BOUNDARY}--\r\n"
    return head.encode() + frame + tail.encode()


def _scan_body(device_id: str, event_id: str, uid: str) -> str:
    # Same concatenation as scanBody() in the sketch.
    return '{"device_id":"' + device_id + '","event_id":"' + event_id + '","card_uid":"' + uid + '"}'


def _firmware_parse(payload: str, key: str) -> str:
    """Port of jsonString(): a plain substring search, not a JSON parser."""
    needle = f'"{key}":'
    at = payload.find(needle)
    if at < 0:
        return ""
    value = at + len(needle)
    while value < len(payload) and payload[value] == " ":
        value += 1
    if value < len(payload) and payload[value] == '"':
        end = payload.find('"', value + 1)
        return payload[value + 1 : end] if end >= 0 else ""
    end = value
    while end < len(payload) and payload[end] not in ",}":
        end += 1
    return payload[value:end]


def test_firmware_sends_the_routes_this_backend_serves():
    for route in ("/api/v1/device/rfid/scans", "/api/v1/device/sessions/", "/api/v1/device/heartbeat"):
        assert route in FIRMWARE
    assert 'addHeader("X-Device-Key"' in FIRMWARE
    assert "timestamp" not in FIRMWARE.lower().replace("no timestamp", "")  # never sends a client clock
    assert 'filename=\\"frame.jpg\\"' in FIRMWARE  # the server rejects an upload with no .jpg/.png name
    assert BOUNDARY in FIRMWARE


def test_hand_built_requests_complete_a_verified_attendance(client, admin):
    room, device = _world(client)
    ada = _student(client, "FW1", "Ada", "L")
    assert _card(client, ada["id"], "A3B2914C").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]])
    headers = {"X-Device-Key": device["api_key"]}

    heartbeat = client.post("/api/v1/device/heartbeat", content="{}", headers={**headers, "Content-Type": "application/json"})
    assert heartbeat.status_code == 200 and heartbeat.json()["recorded"] is True

    body = _scan_body("classroom-node-01", "e17-4", "A3B2914C")
    first = client.post("/api/v1/device/rfid/scans", content=body, headers={**headers, "Content-Type": "application/json"})
    assert first.status_code == 200
    # The network dropped the reply. The firmware repeats the SAME event id.
    retry = client.post("/api/v1/device/rfid/scans", content=body, headers={**headers, "Content-Type": "application/json"})
    assert retry.text == first.text, "a retried event must get the identical stored answer"
    payload = first.text
    assert _firmware_parse(payload, "result_code") == "VERIFICATION_PENDING"
    session_id = _firmware_parse(payload, "session_id")
    assert session_id.isdigit()

    frame = make_tagged_png("probe:AAA")
    upload = client.post(
        f"/api/v1/device/sessions/{session_id}/image",
        content=_multipart(frame),
        headers={**headers, "Content-Type": f"multipart/form-data; boundary={BOUNDARY}"},
    )
    assert upload.status_code == 200, upload.text
    assert _firmware_parse(upload.text, "result_code") == "FACE_VERIFIED"
    assert _firmware_parse(upload.text, "attendance_created") == "true"
    assert attendance_count() == 1
    # The reply to the upload was lost and the firmware sends the same frame again: same final answer, no second row.
    again = client.post(
        f"/api/v1/device/sessions/{session_id}/image",
        content=_multipart(frame),
        headers={**headers, "Content-Type": f"multipart/form-data; boundary={BOUNDARY}"},
    )
    assert _firmware_parse(again.text, "result_code") == "FACE_VERIFIED"
    assert attendance_count() == 1


def test_display_messages_fit_a_16_character_lcd_and_every_code_has_feedback():
    from app.core.result_codes import ALL_CODES, DISPLAY_MESSAGES

    assert set(DISPLAY_MESSAGES) == ALL_CODES
    for code, message in DISPLAY_MESSAGES.items():
        assert len(message) <= 16, f"{code}: {message!r} does not fit one LCD row"
    # The firmware treats exactly one code as success and one as neutral. Everything else is a rejection.
    assert re.search(r'code == "FACE_VERIFIED" && created', FIRMWARE)
    assert re.search(r'code == "ALREADY_MARKED"', FIRMWARE)


def _code_only(text: str) -> str:
    """The sketch with // and /* */ comments removed, so a warning in a comment is not mistaken for a call."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?<!:)//[^\n]*", "", text)


def test_firmware_never_disables_certificate_checking_or_falls_back_to_plain_http():
    code = _code_only(FIRMWARE)
    assert "setInsecure" not in code, "certificate validation must never be switched off"
    assert "secureClient.setCACert(ROOT_CA_PEM)" in code
    assert "http.begin(secureClient, url)" in code
    # Plain http only when the build explicitly allows it, and never for an https:// URL.
    assert re.search(r"ALLOW_INSECURE_HTTP && url\.startsWith\(\"http://\"\)", code)
    assert "ALLOW_INSECURE_HTTP 0" in code
    # A failed TLS request is a network error, and nothing prints the device key.
    assert not re.search(r"Serial\.print(ln)?\([^)]*DEVICE_API_KEY", code)


def test_example_config_defaults_to_https_and_keeps_secrets_out_of_git():
    config = (Path(FIRMWARE_DIR) / "config.example.h").read_text(encoding="utf-8")
    base = re.search(r'#define SERVER_BASE "([^"]+)"', config).group(1)
    assert base.startswith("https://")
    assert re.search(r"^// #define ALLOW_INSECURE_HTTP 1", config, re.M), "insecure mode must be opt-in and commented out"
    assert "PASTE-THE-CA-CERTIFICATE" in config
    ignore = (Path(FIRMWARE_DIR).parents[1] / ".gitignore").read_text(encoding="utf-8")
    assert "config.h" in ignore
