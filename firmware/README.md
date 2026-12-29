# Firmware: Arduino Uno reader + ESP32-S3-CAM terminal

All board code lives here. One folder per board, nothing else.

| Folder | Board | Tool | What it is |
|---|---|---|---|
| `uno_reader/` | Arduino Uno | Arduino IDE | RC522 card reader, LCD, distance sensor, buzzer. Shows the server's answers and the status of the ESP32 |
| `esp32_cam/` | ESP32-S3-CAM | VS Code + PlatformIO | Wi-Fi, camera, talks to the attendance server |
| `uno_link_test/` | Arduino Uno | Arduino IDE | Only for the wire test (section 5). Not part of the product |
| `docs/` | | | `FIRST_DAY_GUIDE.md` (step by step), `ENCLOSURE_CHECKLIST.md`, `examples/` (JSON of the device calls) |

The electronics team's original bench sketches stay in `ESP32_RFID_Attendance_System/`. They never talk to the server and the app does not use them.

**Why PlatformIO for the ESP32?** It pins the compiler and the ESP32 library to one version (`espressif32@6.9.0`, Arduino-ESP32 2.0.17), so the build cannot change under you, and the board settings live in `platformio.ini` instead of menus you must remember. The same code also builds in Arduino IDE (it did, and your board came online with it): the fault found on the bench was the two wires between the boards, not the IDE.

## 1. Install (once)

**Arduino Uno:** Arduino IDE 2.x. Libraries (Tools > Manage Libraries): **MFRC522** (GithubCommunity) and **LiquidCrystal I2C** (Frank de Brabander). Board: Arduino Uno.

**ESP32:** Visual Studio Code, then the extension **PlatformIO IDE** (Extensions icon, search "PlatformIO IDE", Install, wait until it finishes, restart VS Code). The first build downloads the toolchain (a few hundred MB, needs internet, takes several minutes).

Each board has its own USB cable and its own COM port. Close a Serial Monitor before uploading to the same port, and never open two monitors on one port.

## 2. Configure the ESP32 (five lines)

1. On the Devices page of the dashboard create a device: **Device ID** you choose (letters, digits, dash, underscore, 3+ characters), **Mode: Physical device**, a class. Copy the **key shown once**.
2. In VS Code: File > Open Folder > `firmware/esp32_cam`. In `include/`, copy `config.example.h` to `config.h`.
3. In `config.h` edit the five lines marked `<== EDIT`: `WIFI_SSID`, `WIFI_PASSWORD` (2.4 GHz only), `DEVICE_API_KEY`, `DEVICE_ID` (exactly as typed in the dashboard), `SERVER_BASE`.
   - Bench test: `SERVER_BASE "http://<laptop-ip>:8000"` (no `/` at the end) and remove the two slashes before `#define ALLOW_INSECURE_HTTP 1`. The server must run with `--host 0.0.0.0` and the firewall must allow port 8000 (Private network).
   - Classroom: `https://` with the CA certificate in `ROOT_CA_PEM`. See `docs/production-readiness.md`.
4. `config.h` is ignored by git. Never paste its content (Wi-Fi password, key) in a chat or a photo.

## 3. Build and upload the ESP32

Bottom bar of VS Code: **check mark** = Build, **arrow** = Upload, **plug** = Serial Monitor (115200).

Pick the environment first (bottom bar, "Switch PlatformIO Project Environment"):

| Environment | Use it when |
|---|---|
| `app` | **Default.** No PSRAM. This is how your board ran in Arduino IDE (its monitor said `PSRAM not found`). Works on every module |
| `app_psram_opi` | the silver shield of the module says **R8** (for example `ESP32-S3-WROOM-1-N16R8`). Octal PSRAM, better camera buffers |
| `app_psram_quad` | the shield says **R2** (for example `N8R2`). Quad PSRAM |
| `link_test` | only for the wire test (section 5) |

A wrong PSRAM choice makes the board restart over and over: go back to `app` and upload again. If the Serial Monitor stays empty (a board whose only USB port is the S3's own), remove the `;` in front of `-DARDUINO_USB_CDC_ON_BOOT=1` in `platformio.ini`.

If the upload does not start: hold **BOOT**, press **RST**, release **BOOT**, then upload again.

Expected Serial Monitor after the reset:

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

A `Status |` line appears every 10 seconds. It says in one line which part is missing.

## 4. Upload the Uno

Open `uno_reader/uno_reader.ino`. Board **Arduino Uno**, its port. At the top: `BENCH_FAKE_ESP32 0` for real use (1 = test the reader alone, no ESP32), `LCD_COLS 20` / `LCD_ROWS 4` for a 20x4 screen, `LCD_ADDRESS 0x27` (try 0x3F if blank). Upload. Serial Monitor 9600.

LCD rows 3 and 4 show the link: `ESP32:OK WiFi:OK` / `Server:OK Camera:OK`. `NO` = failed, `--` = not known yet. With the ESP32 off you see `ESP32:NO`: that is normal.

### Every time you power the device
1. Server running (`--host 0.0.0.0`). Laptop and ESP32 on the same Wi-Fi.
2. Power the Arduino: LCD `Attendance Ready`.
3. Power the ESP32 and wait about 30 seconds. LCD rows 3 and 4 turn to `OK`.
4. Dashboard > **Physical log**: the cards for Arduino, ESP32 and Server are green, and "What to do now" tells the next step.
5. Open a lesson (My classes > Start), tap a registered card, look at the camera.

## 5. The two boards do not talk (`ESP32:NO` stays): wire test and wire finder

Do this before anything else. It needs no Wi-Fi, no card and no server.

1. Uno: upload `uno_link_test/uno_link_test.ino`. Serial Monitor 9600.
2. ESP32: in VS Code choose the environment **`link_test`**, upload, Serial Monitor 115200.
3. Wait one round (about 30 seconds). The ESP32 tries every free GPIO, one at a time, and reports:
   - ESP32 monitor: `HEARD the Uno on GPIO nn` means the Uno TX wire reaches GPIO nn. Put `#define READER_RX_PIN nn` in `config.h` if it is not 1.
   - Uno monitor: `GPIO nn heard` means the ESP32 pin nn reaches the Uno RX wire. Put `#define READER_TX_PIN nn` in `config.h` if it is not 2.
   - Nothing heard: see the checklist below.
4. Upload `uno_reader` and the `app` environment again afterwards.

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

Camera pins are in `esp32_cam/include/camera_pins.h` (the team's values, which ran on the board). LED pins are optional and unset (`LED_GREEN_PIN` / `LED_RED_PIN` in `uno_reader.ino`, to be confirmed with the electronics team).

## 8. Link protocol (9600 baud, 8N1, lines end with `\n`)

```text
Arduino -> ESP32   04A1B2C3            card UID
Arduino -> ESP32   HB                  every 3 s
ESP32 -> Arduino   HB:111              wifi, server, camera (1 ok, 0 failed, - unknown)
ESP32 -> Arduino   MSG:Look at camera  progress, then OK:Attendance OK or ERR:Unknown card
```

The ESP32 also reports `reader_link_age_s`, `camera_ready`, `wifi_rssi`, `uptime_s` and `fw` in its heartbeat. The dashboard uses them for the Arduino and ESP32 panels.

## 9. Not verified

- Compiled: Uno 43 % of flash; ESP32-S3 29 % (Arduino-ESP32 2.0.17, `app` and PSRAM variants, `link_test`). **PlatformIO itself was not run** when this was written (its package servers were not reachable); the same source was built with the same ESP32 library version through arduino-cli.
- **Nothing has been run end to end on your boards.** The server calls are covered by the repository's contract tests.
- Not confirmed: that GPIO 1 and 2 are free on your exact S3 board, the LCD size and address, whether the buzzer is active or passive, face accuracy, liveness.
