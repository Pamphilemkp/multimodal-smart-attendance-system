import threading

import httpx

from app.devices.cameras import CameraError, capture_frame
from app.devices.serial_rfid import parse_rfid_line, run_read_loop
from tests.fakes import make_tagged_png


def test_parse_rfid_lines():
    assert parse_rfid_line("RFID:a3:b2-914c\n") == "a3:b2-914c"
    assert parse_rfid_line("rfid:ABC") == "ABC"
    assert parse_rfid_line("hello") is None
    assert parse_rfid_line("RFID:") is None


def test_serial_loop_reconnects_and_dispatches():
    class Boom:
        def __enter__(self):
            raise RuntimeError("port closed")

        def __exit__(self, *args):
            return False

    class Good:
        def __init__(self):
            self.lines = [b"noise\n", b"RFID:ab-12\n", b""]

        def readline(self):
            return self.lines.pop(0) if self.lines else b""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    factories = [lambda: Boom(), lambda: Good()]

    def factory():
        return factories.pop(0)()

    seen = []
    stop = threading.Event()
    run_read_loop(factory, seen.append, stop, reconnect_seconds=0)
    assert seen == ["ab-12"]


def test_http_camera_validates_bytes():
    payload = make_tagged_png("noface")

    def handler(request):
        if request.url.path == "/missing":
            return httpx.Response(404, content=b"nope")
        return httpx.Response(200, content=payload, headers={"content-type": "image/png"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    data = capture_frame("http://camera.local/capture", 2, 5_000_000, client=client)
    assert data.startswith(b"\x89PNG")
    try:
        capture_frame("http://camera.local/missing", 2, 5_000_000, client=client)
    except CameraError as exc:
        assert exc.message == "Camera error"
    else:
        raise AssertionError("expected camera error")
    try:
        capture_frame("http://camera.local/capture", 2, 20, client=client)
    except CameraError as exc:
        assert exc.message == "Image too large"
    else:
        raise AssertionError("expected size error")
