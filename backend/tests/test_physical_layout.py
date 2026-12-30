"""The physical folder: two ESP32 variants that must stay identical, and no secrets in git."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PHYSICAL = REPO / "physical"


def _same(a: Path, b: Path) -> bool:
    return a.read_bytes() == b.read_bytes()


def test_arduino_ide_and_platformio_variants_are_identical_copies():
    pio, ide = PHYSICAL / "esp32_platformio", PHYSICAL / "esp32_arduino_ide"
    assert _same(pio / "src" / "main.cpp", ide / "esp32_arduino_ide.ino"), "run: python physical/tools/sync_esp32.py"
    assert _same(pio / "include" / "config.example.h", ide / "config.example.h")
    assert _same(pio / "include" / "camera_pins.h", ide / "camera_pins.h")
    assert _same(pio / "src" / "link_test.cpp", PHYSICAL / "link_test" / "esp32_link_test" / "esp32_link_test.ino")


def test_every_arduino_ide_sketch_folder_is_named_like_its_ino_file():
    for ino in PHYSICAL.rglob("*.ino"):
        assert ino.parent.name == ino.stem, f"{ino}: Arduino IDE needs the folder name to equal the file name"


def test_real_config_files_are_never_tracked():
    out = subprocess.run(["git", "ls-files", "physical"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    assert not [path for path in out if path.endswith("/config.h")], "config.h holds the Wi-Fi password and the device key"


def test_config_example_has_no_real_secrets():
    text = (PHYSICAL / "esp32_platformio" / "include" / "config.example.h").read_text(encoding="utf-8")
    assert '"your-password"' in text and "paste-the-key" in text


def test_fake_board_tool_drives_the_real_device_routes(client, admin):
    """physical/tools/fake_board.py against the real backend: heartbeat, unknown card, known card."""
    import importlib.util
    import json as _json

    from tests.factories import open_manual_session
    from tests.fakes import make_tagged_png
    from tests.test_system import _card, _enroll, _student, _world

    spec = importlib.util.spec_from_file_location("fake_board", PHYSICAL / "tools" / "fake_board.py")
    fake = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fake)

    room, device = _world(client)
    ada = _student(client, "S100", "Ada", "Lovelace")
    assert _card(client, ada["id"], "AAAA1111").status_code == 201
    assert _enroll(client, ada["id"], "embed:AAA").status_code == 201
    open_manual_session(client, room["id"], [ada["id"]], code="cu113")

    def call(method, path, headers, body):
        response = client.request(method, path, headers=headers, content=body)
        return response.status_code, response.json()

    lines: list[str] = []
    assert fake.run(call, device["device_id"], device["api_key"], "AAAA1111", make_tagged_png("probe:AAA"), True, say=lines.append)
    text = "\n".join(lines)
    assert "Heartbeat: accepted" in text and "VERIFICATION_PENDING" in text and "attendance_created=True" in text
    assert device["api_key"] not in text

    wrong = []
    assert not fake.run(call, device["device_id"], "x" * 40, "AAAA1111", None, True, say=wrong.append)
    assert "REFUSED" in wrong[0]
    unknown = []
    fake.run(call, device["device_id"], device["api_key"], "BBBB2222", None, False, say=unknown.append)
    assert any("not assigned to a student" in line for line in unknown)
