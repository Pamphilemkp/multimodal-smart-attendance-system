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


def test_camera_url_blocks_metadata_link_local_and_other_schemes():
    blocked = [
        "file:///etc/passwd",
        "ftp://camera.local/snap",
        "gopher://camera.local/",
        "http://169.254.169.254/latest/meta-data",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://user:secret@camera.local/snap",
    ]
    for url in blocked:
        try:
            capture_frame(url, 1, 1000)
        except CameraError as exc:
            assert exc.message == "Camera error"
        else:
            raise AssertionError(url)

    def link_local(host, port):
        return [(None, None, None, None, ("169.254.10.2", port))]

    try:
        capture_frame("http://camera.local/capture", 1, 1000, resolver=link_local)
    except CameraError as exc:
        assert exc.message == "Camera error"
    else:
        raise AssertionError("resolved link-local address was fetched")


def test_camera_allowlist_rejects_other_hosts(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    previous = settings.camera_allowed_hosts
    settings.camera_allowed_hosts = "camera.example"
    try:
        try:
            capture_frame("http://camera.local/capture", 1, 1000, resolver=lambda host, port: [])
        except CameraError as exc:
            assert exc.message == "Camera error"
        else:
            raise AssertionError("host outside the configured list was allowed")
    finally:
        settings.camera_allowed_hosts = previous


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
