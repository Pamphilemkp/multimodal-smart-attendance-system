"""A pretend ESP32 + Arduino. Tests the SERVER side with the real device key, without any hardware.

It makes the same calls the real board makes: heartbeat, card tap, photo upload. Use it to check, before the
boards are wired, that the dashboard, the device id, the key and the lesson are all set up correctly.
If this works and the real board does not, the fault is in the board, its config.h or its wires.

Only the Python standard library is needed.

    python physical/tools/fake_board.py --server http://192.168.5.216:8000 --device-id classroom-node-01 --uid 72F13376

The device key is read from the environment variable DEVICE_API_KEY (or typed when asked). It is never printed.
Add --image face.jpg to also upload a photo for the tap, as the camera would.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from typing import Callable

Transport = Callable[[str, str, dict, bytes | None], tuple[int, dict]]


def urllib_transport(base: str) -> Transport:
    def call(method: str, path: str, headers: dict, body: bytes | None) -> tuple[int, dict]:
        request = urllib.request.Request(base.rstrip("/") + path, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                raw = response.read()
                return response.status, json.loads(raw or b"{}")
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                return error.code, json.loads(raw or b"{}")
            except ValueError:
                return error.code, {"detail": raw.decode("utf-8", "replace")[:200]}
        except OSError as error:
            return 0, {"detail": f"cannot reach the server: {error}"}

    return call


def multipart(image: bytes) -> tuple[bytes, str]:
    boundary = "----fakeboard" + uuid.uuid4().hex[:12]
    head = f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="frame.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'
    tail = f"\r\n--{boundary}--\r\n"
    return head.encode() + image + tail.encode(), f"multipart/form-data; boundary={boundary}"


def send_heartbeat(call: Transport, key: str, arduino_ok: bool) -> tuple[int, dict]:
    beat = {"reader_link_age_s": 2 if arduino_ok else -1, "camera_ready": True, "wifi_rssi": -55, "uptime_s": 300, "fw": "fake-board"}
    return call("POST", "/api/v1/device/heartbeat", {"X-Device-Key": key, "Content-Type": "application/json"}, json.dumps(beat).encode())


def run(call: Transport, device_id: str, key: str, uid: str, image: bytes | None, arduino_ok: bool, say=print) -> bool:
    """Returns True when every step was accepted. Prints one line per step."""
    auth = {"X-Device-Key": key}
    json_headers = {**auth, "Content-Type": "application/json"}

    status, body = send_heartbeat(call, key, arduino_ok)
    if status == 0:
        say(f"1. Heartbeat: FAILED. {body['detail']}")
        say("   The address is wrong, the server is not running, or it was started without --host 0.0.0.0.")
        return False
    if status in (401, 403):
        say("1. Heartbeat: REFUSED (401). The device key is wrong or revoked: use Rotate key on the Devices page.")
        return False
    if status != 200 or not body.get("recorded"):
        say(f"1. Heartbeat: HTTP {status}, recorded={body.get('recorded')}. The device must be mode 'Physical device' and active.")
        return False
    say("1. Heartbeat: accepted. The dashboard now shows this board as connected.")

    payload = {"device_id": device_id, "event_id": f"fake-{uuid.uuid4().hex[:10]}", "card_uid": uid}
    status, body = call("POST", "/api/v1/device/rfid/scans", json_headers, json.dumps(payload).encode())
    if status in (401, 403):
        say("2. Card tap: REFUSED. The key does not belong to this device id.")
        return False
    if status == 404:
        say("2. Card tap: HTTP 404. No device with this device id. It must be spelled exactly as on the Devices page.")
        return False
    if status != 200:
        say(f"2. Card tap: HTTP {status}: {body.get('detail', '')}")
        return False
    code = body.get("result_code")
    say(f"2. Card tap: {code} - {body.get('display_message', '')}")
    if code != "VERIFICATION_PENDING":
        hints = {
            "STUDENT_NOT_FOUND": "This card is not assigned to a student yet (Students > the student > RFID card).",
            "NO_OPEN_SESSION": "No lesson is open for this device's room. Open one on the Physical log page.",
        }
        if code in hints:
            say("   " + hints[code])
        return code in {"ALREADY_MARKED"}
    if image is None:
        say("3. Photo: skipped (add --image face.jpg to upload one). The lesson monitor shows the tap as waiting.")
        return True
    data, content_type = multipart(image)
    status, body = call("POST", f"/api/v1/device/sessions/{body['session_id']}/image", {**auth, "Content-Type": content_type}, data)
    say(f"3. Photo: HTTP {status}, {body.get('result_code')} - {body.get('display_message', '')}, attendance_created={body.get('attendance_created')}")
    return status == 200


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--server", required=True, help="for example http://192.168.5.216:8000 (no slash at the end)")
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--uid", required=True, help="card UID, for example 72F13376")
    parser.add_argument("--image", help="a JPEG to upload as the camera photo")
    parser.add_argument("--no-arduino", action="store_true", help="report that the Arduino wires are NOT working")
    parser.add_argument("--repeat", type=int, default=1, help="then send the heartbeat this many more times, 5 s apart (keeps the board 'online' while you look at the dashboard)")
    args = parser.parse_args(argv)
    key = os.environ.get("DEVICE_API_KEY") or getpass.getpass("Device key (typing is hidden): ")
    image = open(args.image, "rb").read() if args.image else None
    call = urllib_transport(args.server)
    ok = run(call, args.device_id, key, args.uid.strip().upper(), image, not args.no_arduino)
    for _ in range(max(0, args.repeat - 1)):
        time.sleep(5)
        send_heartbeat(call, key, not args.no_arduino)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
