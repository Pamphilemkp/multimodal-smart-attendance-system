"""Keep the Arduino IDE copy of the ESP32 program identical to the PlatformIO one.

The PlatformIO folder (physical/esp32_platformio) is the master. Run this after editing it:

    python physical/tools/sync_esp32.py

It copies main.cpp to esp32_arduino_ide/esp32_arduino_ide.ino, the two headers next to it, and the link test to
link_test/esp32_link_test/esp32_link_test.ino. backend/tests/test_physical_layout.py fails if they drift apart.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIO = ROOT / "esp32_platformio"
IDE = ROOT / "esp32_arduino_ide"
LINK = ROOT / "link_test" / "esp32_link_test"

PAIRS = [
    (PIO / "src" / "main.cpp", IDE / "esp32_arduino_ide.ino"),
    (PIO / "include" / "config.example.h", IDE / "config.example.h"),
    (PIO / "include" / "camera_pins.h", IDE / "camera_pins.h"),
    (PIO / "src" / "link_test.cpp", LINK / "esp32_link_test.ino"),
]


def main() -> None:
    for source, target in PAIRS:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        print(f"{source.relative_to(ROOT)} -> {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
