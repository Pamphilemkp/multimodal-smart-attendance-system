# Physical environment: Arduino Uno reader + ESP32-S3-CAM terminal

All board code lives here, next to `backend/` and `frontend/`. The dashboard has a matching guide: **Physical setup** (sidebar) with the wiring diagram, both upload options and the exact lines for `config.h`, which also tells you which step you are on.

```text
physical/
  uno_reader/                 Arduino Uno: card reader, LCD, sensor, buzzer      (Arduino IDE)
  esp32_arduino_ide/          ESP32-S3-CAM program, version for Arduino IDE      (try this ...)
  esp32_platformio/           ESP32-S3-CAM program, version for VS Code + PlatformIO  (... or this)
  link_test/                  wire test: uno_link_test + esp32_link_test (Arduino IDE; PlatformIO uses env "link_test")
  tools/fake_board.py         pretend board: tests the server side with no hardware
  tools/sync_esp32.py         keeps the two ESP32 folders identical
  docs/                       FIRST_DAY_GUIDE.md, ENCLOSURE_CHECKLIST.md, examples/
```

Both ESP32 folders contain the **same program** (a test fails if they differ; the PlatformIO folder is the master, `python physical/tools/sync_esp32.py` refreshes the Arduino IDE copy). Use whichever you prefer, or try both. Only the tool around it differs. The Arduino Uno always uses Arduino IDE.

The electronics team's original bench sketches stay in `ESP32_RFID_Attendance_System/`. They never talk to the server and the app does not use them.

## 0. What the dashboard side needs (any option)

1. Server running with `--host 0.0.0.0` (not 127.0.0.1). Laptop and ESP32 on the same 2.4 GHz Wi-Fi. Windows Firewall: allow TCP 8000 on the Private network.
2. Devices page: create a device. **Device ID** of your choice, **Mode: Physical device**, a **class**. A window shows the **key once** together with four ready-to-paste `config.h` lines (device id, key, server address, http switch). Lost it? **Regenerate key**.
3. Students: card assigned, face enrolled, consent given. Then open a lesson from the Physical log page (**Open a lesson now**).

Test this side first, without any board:

```bash
python physical/tools/fake_board.py --server http://<laptop-ip>:8000 --device-id classroom-node-01 --uid 72F13376
```

It asks for the device key (hidden; or set `DEVICE_API_KEY`), sends a heartbeat, a card tap and optionally a photo (`--image face.jpg`). If it prints three accepted steps, the dashboard, device id, key and lesson are right, and any remaining fault is in the boards, their `config.h` or the wires.

## 1. Install (once)

**Arduino Uno:** Arduino IDE 2.x. Libraries (Tools > Manage Libraries): **MFRC522** (GithubCommunity) and **LiquidCrystal I2C** (Frank de Brabander).

**ESP32, option A (Arduino IDE):** Boards Manager > **esp32 by Espressif Systems**, version **2.0.17** (choose it in the version list; 3.x was not tested).

**ESP32, option B (PlatformIO):** Visual Studio Code + extension **PlatformIO IDE**. The first build downloads the toolchain (a few hundred MB).

Each board has its own USB cable and COM port. Close a Serial Monitor before uploading to the same port.

## 2. Configure the ESP32 (five lines)

1. Copy `config.example.h` to `config.h` **in the same folder** and edit the copy. PlatformIO: `esp32_platformio/include/`. Arduino IDE: `esp32_arduino_ide/` (next to the `.ino`; close and reopen the sketch so it shows as a tab).
2. Edit the five lines marked `<== EDIT`: `WIFI_SSID`, `WIFI_PASSWORD`, `DEVICE_API_KEY`, `DEVICE_ID` (exactly as in the dashboard), `SERVER_BASE`.
   - Bench test: `SERVER_BASE "http://<laptop-ip>:8000"` (no `/` at the end) and remove the two slashes before `#define ALLOW_INSECURE_HTTP 1`.
   - Classroom: `https://` with the CA certificate in `ROOT_CA_PEM` (`docs/production-readiness.md`).
3. `config.h` is ignored by git. Never paste it, or the Wi-Fi password or key, into a chat or a photo. A missing `config.h` stops the build with one clear message.

## 3. Build and upload the ESP32

**Option A, Arduino IDE** (open `esp32_arduino_ide/esp32_arduino_ide.ino`). Tools menu:

| Setting | Value |
|---|---|
| Board | ESP32S3 Dev Module |
| Partition Scheme | Huge APP (3MB No OTA/1MB SPIFFS) |
| PSRAM | Disabled (safe everywhere; OPI PSRAM only if the module shield says R8, QSPI if R2) |
| USB CDC On Boot | Disabled (Enabled only if the Serial Monitor stays empty) |
| Upload Speed | 460800 |
| Port | the ESP32's COM port |

Click Upload. If it does not start: hold **BOOT**, press **RST**, release **BOOT**. Serial Monitor at 115200.

**Option B, PlatformIO** (VS Code: File > Open Folder > `esp32_platformio`). Bottom bar: check mark = Build, arrow = Upload, plug = Serial Monitor (115200). Environments:

| Environment | Use it when |
|---|---|
| `app` | **Default.** No PSRAM, works on every module (how your board ran with the Arduino IDE) |
| `app_psram_opi` | the module shield says **R8** (for example `N16R8`) |
| `app_psram_quad` | the shield says **R2** |
| `link_test` | only the wire test (section 5) |

A wrong PSRAM choice makes the board restart over and over: go back to `app`. If the monitor stays empty, remove the `;` before `-DARDUINO_USB_CDC_ON_BOOT=1` in `platformio.ini`.

Expected Serial Monitor after the reset (both options):

```text
=== Attendance terminal (firmware app-integrated-2) ===
Wi-Fi network : <your network>
Server        : http://192.168.x.x:8000
Device id     : classroom-node-01
Device key    : set
Plain http    : allowed (bench test only)
Arduino wires : RX GPIO1, TX GPIO2, 9600 baud
Status | wifi=OK server=OK camera=OK arduino=OK | bytes from Arduino: 123 (RX GPIO1, TX GPIO2)
```

A `Status |` line appears every 10 seconds. It says which part is missing.

## 4. Upload the Uno

Open `uno_reader/uno_reader.ino` (Arduino IDE). Board **Arduino Uno**, its port. At the top: `BENCH_FAKE_ESP32 0` for real use (1 = test the reader alone, no ESP32), `LCD_COLS 20` / `LCD_ROWS 4` for a 20x4 screen, `LCD_ADDRESS 0x27` (try 0x3F if blank). Upload. Serial Monitor 9600.

LCD rows 3 and 4 show the link: `ESP32:OK WiFi:OK` / `Server:OK Camera:OK`. `NO` = failed, `--` = not known yet. With the ESP32 off you see `ESP32:NO`: that is normal.

### Every time you power the device
1. Server running (`--host 0.0.0.0`). Laptop and ESP32 on the same Wi-Fi.
2. Power the Arduino: LCD `Attendance Ready`.
3. Power the ESP32 and wait about 30 seconds. LCD rows 3 and 4 turn to `OK`.
4. Dashboard > **Physical log**: the cards for Arduino, ESP32 and Server are green, and "What to do now" tells the next step.
5. Open a lesson (My classes > Start), tap a registered card, look at the camera.

## 5. The two boards do not talk (`ESP32:NO` stays): wire test and wire finder

Do this before anything else. It needs no Wi-Fi, no card and no server.

1. Uno: upload `link_test/uno_link_test/uno_link_test.ino`. Serial Monitor 9600.
2. ESP32: PlatformIO environment **`link_test`**, or in Arduino IDE open `link_test/esp32_link_test/esp32_link_test.ino` (same Tools settings). Upload, Serial Monitor 115200.
3. Wait one round (about 30 seconds). The ESP32 tries every free GPIO, one at a time, and reports:
   - ESP32 monitor: `HEARD the Uno on GPIO nn` means the Uno TX wire reaches GPIO nn. Put `#define READER_RX_PIN nn` in `config.h` if it is not 1.
   - Uno monitor: `GPIO nn heard` means the ESP32 pin nn reaches the Uno RX wire. Put `#define READER_TX_PIN nn` in `config.h` if it is not 2.
   - Nothing heard: see the checklist below.
4. Upload `uno_reader` and the real ESP32 program (`app` environment, or `esp32_arduino_ide`) again afterwards.

Checklist when nothing is heard (power off while changing wires):
- Level converter (blue 4-channel board): **HV** to Arduino 5 V, **LV** to ESP32 3.3 V, and **GND on both sides joined** with Arduino GND and ESP32 GND. Without both supplies it passes nothing.
- Channel A: Arduino **D3** (TX) to HV1, LV1 to the ESP32 RX pin. Channel B: ESP32 TX pin to LV2, HV2 to Arduino **D2** (RX). TX goes to RX, never TX to TX. If it still hears nothing, swap the two Uno wires and run the test again.
- Wires land on the pins printed **IO1** and **IO2** on the ESP32 board, not on pins labelled RX/TX (those are GPIO 44/43).
- Both boards powered, a common ground, a jumper not half out of the breadboard.

## 6. Reading the results

| Uno Serial Monitor (9600) | ESP32 Serial Monitor (115200) | Meaning and fix |
|---|---|---|
| no `Sent to ESP32:` line | | The Uno is in bench mode (`BENCH_FAKE_ESP32 1`) or the card was not read |
| `Sent to ESP32: 04A1B2C3`, then `No answer: ESP32?` | `bytes from Arduino: 0` | The wire does not reach the ESP32: run section 5 |
| same | `From Arduino:` with strange characters | Baud or ground: both 9600, grounds joined |
| | `Device offline` repeating | Not on Wi-Fi: name, password, 2.4 GHz only |
| | `Refusing plain http` | `ALLOW_INSECURE_HTTP 1` missing in `config.h` (bench only) |
| | `Device key : NOT SET` | `DEVICE_API_KEY` still the example text |
| `Server unreachable` | `Server answer to the card scan: HTTP -1` | Laptop address in `SERVER_BASE`, same Wi-Fi, firewall, `--host 0.0.0.0`. Test `http://<ip>:8000/api/v1/health` from a phone |
| `Device error` | `HTTP 401` | Wrong key or Device ID (Rotate key on the Devices page) |
| `Unknown card` | `HTTP 200` | UID not assigned to a student: copy it from the Physical log |
| `Not enrolled` / `No open session` | `HTTP 200` | Student not in the class, or no open lesson for this device |
| `Camera error` | `Camera init failed` | Camera pins (`include/camera_pins.h`), PSRAM environment, power |
| `Look at camera` then OK or ERR | photo taken | Working |

"Opens the camera" means: after the card is accepted the ESP32 prints `Look at camera` and takes the photo about a second later. There is no live video.

## 7. Wiring

This is the wiring the code is written for (it matches the electronics team's tables: LCD 20x4 I2C on A4/A5, buzzer D5, HC-SR04 D6/D7). **First test:** set `BENCH_FAKE_ESP32 1` and `USE_DISTANCE_GATE 0` in `uno_reader.ino` to prove reader, screen and buzzer alone; then set them back to `0` and `1`.

Power everything off while wiring. Common ground everywhere.

| From | To |
|---|---|
| RC522 SDA/SS, SCK, MOSI, MISO, RST | Uno D10, D13, D11, D12, D9 |
| RC522 3.3 V, GND | Uno 3.3 V, GND (**never 5 V**) |
| HC-SR04 VCC, TRIG, ECHO, GND | 5 V, D6, D7, GND |
| LCD SDA, SCL, VCC, GND | A4, A5, 5 V, GND |
| Buzzer signal, GND | D5, GND |
| Uno D3 (TX) | level converter HV1, then LV1 to ESP32 GPIO 1 (RX) |
| ESP32 GPIO 2 (TX) | level converter LV2, then HV2 to Uno D2 (RX) |
| Converter HV, LV, GND | Uno 5 V, ESP32 3.3 V, both GND |
| ESP32-S3 power | its own USB-C cable |

Camera pins are in `esp32_platformio/include/camera_pins.h` (identical copy in `esp32_arduino_ide`) (the team's values, which ran on the board). LED pins are optional and unset (`LED_GREEN_PIN` / `LED_RED_PIN` in `uno_reader.ino`, to be confirmed with the electronics team).

## 8. Link protocol (9600 baud, 8N1, lines end with `\n`)

```text
Arduino -> ESP32   04A1B2C3            card UID
Arduino -> ESP32   HB                  every 3 s
ESP32 -> Arduino   HB:111              wifi, server, camera (1 ok, 0 failed, - unknown)
ESP32 -> Arduino   MSG:Look at camera  progress, then OK:Attendance OK or ERR:Unknown card
```

The ESP32 also reports `reader_link_age_s`, `camera_ready`, `wifi_rssi`, `uptime_s` and `fw` in its heartbeat. The dashboard uses them for the Arduino and ESP32 panels.

## 9. Not verified

- Compiled: Uno 43 % of flash; ESP32-S3 29 % (Arduino-ESP32 2.0.17): the Arduino IDE folder as shipped, the PlatformIO sources with and without PSRAM, and both link tests. **PlatformIO itself was not run** when this was written (its package servers were not reachable); the same source was built with the same ESP32 library version through arduino-cli. The Arduino IDE menu itself was not driven either.
- **Nothing has been run end to end on your boards.** The server calls are covered by the repository's contract tests.
- Not confirmed: that GPIO 1 and 2 are free on your exact S3 board, the LCD size and address, whether the buzzer is active or passive, face accuracy, liveness.
