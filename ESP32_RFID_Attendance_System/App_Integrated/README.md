# Attendance-app version of the ESP32_RFID_Attendance_System

**New to electronics? Start with [`FIRST_DAY_GUIDE.md`](FIRST_DAY_GUIDE.md)**: how the pieces talk, how to read a card's UID and register it on a student, and the step-by-step for the day the boards are plugged in.

The electronics team's sketches (`Arduino_Attendance_Controller`, `ESP32_Camera`) prove that the reader, the LCD, the
distance sensor and the camera work. They stay in this folder, unchanged, as **bench tests**. They never talk to the
attendance application. The two sketches in this folder do. They keep the team's wiring, pins and hardware, and add
the server side.

| Folder | Board | What it is |
|---|---|---|
| `1_Arduino_Attendance_App/` | Arduino Uno | The team's reader + LCD + HC-SR04 + buzzer sketch, now showing the server's answers |
| `2_ESP32_Attendance_App/` | ESP32-S3 + OV3660 | Wi-Fi client of the attendance server: card -> scan call -> photo -> face verdict |

## What changed compared with the team's sketches

| Topic | Team's version | This version |
|---|---|---|
| Arduino -> ESP32 | `<UID>` line, wait for `OK:<UID>` | Same `<UID>` line. The answer is now `MSG:<text>` (progress), then `OK:<text>` or `ERR:<text>` from the server's verdict |
| ESP32 job | Takes one photo, serves a live page, says OK | Calls `POST /api/v1/device/rfid/scans`, takes the photo only if the server asks ("Look at camera"), uploads it to `POST /api/v1/device/sessions/{id}/image`, reports the server's verdict. Heartbeat every 30 s |
| Who decides attendance | Nobody (no server) | The server only. A photo being taken is not a success |
| Security | Wi-Fi password in `wifi_config.h` | `config.h`: Wi-Fi, device id, **device key** (shown once by the dashboard), server address. `https://` with the CA certificate for real use. Plain `http://` only with `ALLOW_INSECURE_HTTP`, bench only |
| Duplicate protection | none | Every tap gets a unique `event_id`. A retry after a network error reuses it, so it never creates two rows |
| Camera | XGA, 2 frames in PSRAM | VGA JPEG (keeps the upload small), two warm-up frames dropped before the photo. **Your camera pins are unchanged** (`camera_pins.h` is copied from the team's sketch) |
| Live camera page | yes | not in the app sketch. Use the team's `ESP32_Camera` to aim the camera, then flash the app sketch |
| LCD | 16x2 code | `LCD_COLS`/`LCD_ROWS` settings (20x4 or 16x2), address `LCD_ADDRESS`. On a 20x4 the third line shows the card UID: write it down to register the card |
| Reader self-check | none | If the RC522 does not answer, the LCD says `RC522 NOT FOUND` |
| Bench mode | none | `BENCH_FAKE_ESP32 1` in the Uno sketch: test reader, LCD, sensor and buzzer with no ESP32 and no server |

The Uno pins are the team's: RC522 SS D10, RST D9, SCK D13, MOSI D11, MISO D12; HC-SR04 TRIG D6, ECHO D7;
LCD SDA A4, SCL A5; buzzer D5; ESP32 link SoftwareSerial RX D2, TX D3 at 9600 baud.

## Wiring (unchanged from the team's README)

Power everything off while wiring. Common ground everywhere.

| From | To |
|---|---|
| RC522 SDA/SS, SCK, MOSI, MISO, RST | Uno D10, D13, D11, D12, D9 |
| RC522 3.3 V, GND | Uno 3.3 V, GND (**never 5 V**) |
| HC-SR04 VCC, TRIG, ECHO, GND | 5 V, D6, D7, GND |
| LCD SDA, SCL, VCC, GND | A4, A5, 5 V, GND |
| Buzzer signal, GND | D5, GND |
| **Uno D3 (TX) -> ESP32 GPIO 1 (RX)** | through a 1k resistor, with a 2k resistor from the ESP32 side of the 1k to GND (about 3.3 V). Or a level shifter |
| **ESP32 GPIO 2 (TX) -> Uno D2 (RX)** | direct (3.3 V is read as HIGH by the Uno) |
| Uno GND | ESP32 GND |
| ESP32-S3 power | its own USB-C cable |

The RC522 signal wires carry 5 V from the Uno while the module is a 3.3 V part. Many builds run it directly and it
works; a 4-channel level converter on SS, SCK, MOSI and RST (MISO stays direct) is the safer wiring for a permanent
install. See `hardware/YOUR_BUILD.md`.

## Install (once)

1. Arduino IDE 2.x. Libraries: **MFRC522** (GithubCommunity) and **LiquidCrystal I2C** (Frank de Brabander).
2. Boards: add `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json` in
   Preferences, then install **esp32 by Espressif** in the Boards Manager.
3. Compiled here with arduino:avr 1.8.8, esp32 core 4.0.0, MFRC522 1.4.12, LiquidCrystal I2C 1.1.2.

## Test in stages. Stop at the first stage that fails.

**Stage A. The Uno alone, no ESP32, no server (you can do this today).**
1. Open `1_Arduino_Attendance_App`, set `#define BENCH_FAKE_ESP32 1` (and `LCD_COLS`/`LCD_ROWS` if your LCD is 16x2).
2. Board **Arduino Uno**, your port, Upload (no wires need to be unplugged: the link uses D2/D3, not the USB pins).
3. LCD: `Attendance Ready`. Bring your hand closer than 80 cm: `Student Detected / Scan Your Card`. Tap a card:
   `Card Detected`, then `Look at camera`, `Capturing face`, `Verifying face`, then **alternately** `Attendance / Attendance OK`
   (two beeps) and `Not accepted / Unknown card` (low beep). Serial Monitor (9600) prints `RFID UID: <uid>`. **Write the UID down.**
4. If the LCD is blank: wrong `LCD_ADDRESS` (try 0x3F). If it says `RC522 NOT FOUND`: check the reader wires and 3.3 V.
   If it stays on `Waiting Student` with your hand close: the HC-SR04 wiring, or set `USE_DISTANCE_GATE 0`.

**Stage B. The camera alone.** Flash the team's `ESP32_Camera` with the board settings that worked for them. Open the printed IP in a browser: you must see the image. This also
tells you the camera and the 2.4 GHz Wi-Fi are fine. Do not leave it on the board: the next stage replaces it.

**Stage C. The server on your laptop.**
1. Backend: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000` (from `backend`, virtual environment active).
   Frontend as usual. `ipconfig` gives the laptop address, for example `192.168.0.20`.
2. Windows Firewall: allow inbound TCP 8000 on the **Private** profile (bench network only).
3. From a phone on the same Wi-Fi: `http://<laptop-ip>:8000/api/v1/health` must answer. If not, it is the firewall or a
   different network, not the board.
4. Dashboard: create a **Physical device** (Devices page). Give it an id (3 to 64 characters), for example `classroom-node-01`.
   **Copy the key it shows once.** Open a lesson for that room/class. The student needs an active profile, an enrolled
   face, recorded consent, and the card UID from stage A registered on them.
   (No hardware yet? The laptop simulator in Local testing uses the same routes: `README.md` section on `DEV_RFID_SIMULATION`.)

**Stage D. Flash the ESP32 app.**
1. Open `2_ESP32_Attendance_App`. The three tabs are `2_ESP32_Attendance_App.ino`, `config.h`, `camera_pins.h`.
2. In `config.h` edit the five lines marked `<== EDIT`: Wi-Fi name, password, device key, device id, server address
   (`http://<laptop-ip>:8000`), and for this bench test only remove the two slashes before `ALLOW_INSECURE_HTTP 1`.
   Never commit `config.h` after typing real values into it.
3. Board **ESP32S3 Dev Module**, **Partition Scheme: Huge APP (3MB No OTA/1MB SPIFFS)**, **PSRAM: the same value that worked in stage B** (OPI PSRAM is the usual one for an S3 with 8 MB), **USB CDC On Boot: Enabled** if you read the Serial Monitor over the native USB port. Upload.
4. Serial Monitor 115200: `Present card` (with https you see `Setting clock` first). Dashboard **Devices**: the device shows **Online** within a minute. A `401` means a wrong key or device id.

**Stage E. The Uno in real mode.** Set `BENCH_FAKE_ESP32` back to `0`, upload again. Wire the two boards (table above).

**Stage F. A real tap.** Hand near the sensor, tap the registered card, look at the camera.
LCD: `Contacting server`, `Reading card`, `Look at camera`, `Capturing face`, `Verifying face`, then the server's message
(for example `Attendance OK`) and two beeps. Dashboard **Attendance**: one new row. Rejections create no row: **Diagnostics** lists them.

**Stage G. Refusals you must see.** Unregistered card (`Unknown card`), covering the camera, a different face, the same card
twice (`Already marked`), Wi-Fi off (`Server unreachable` after three tries).

## When you move to the physical installation

- Put the server on a fixed address and use **https**: `SERVER_BASE "https://<host name>"`, delete `ALLOW_INSECURE_HTTP`,
  paste the CA certificate in `ROOT_CA_PEM`, set `NTP_SERVER` if `pool.ntp.org` is blocked. Guide: `hardware/CONNECT_PHYSICAL.md`.
- Campus Wi-Fi often isolates clients: if the phone reaches `/health` but the board does not, ask IT for a wired or whitelisted path.
- Mount the camera at face height, 30 to 60 cm from the face, light in front of the student, not behind.
- Power the ESP32-S3 from a proper 5 V supply (camera and Wi-Fi spikes reset weak USB ports).
- Keep the sensor, reader and camera at the same spot so the student does not move between the tap and the photo.

## Messages you may see (LCD / ESP32 Serial Monitor)

| Text | Meaning |
|---|---|
| `Device offline` | no Wi-Fi, or the photo upload got no answer |
| `Server unreachable` | the scan call failed three times: address, firewall, server not running |
| `Device error` | 401: wrong or revoked device key, wrong device id, or the device is switched off on the dashboard |
| `Camera error` | camera did not return a whole JPEG: pins, PSRAM setting, power |
| `No answer: ESP32?` | the Uno heard nothing for 60 s: wires D2/D3, GPIO1/2, common ground, the ESP32 not running the app sketch |
| the server's text | `Unknown card`, `Not enrolled`, `No enrolled face`, `Face mismatch`, `No face detected`, `Multiple faces`, `Already marked`, `No open session`, `Session closed`, `Wrong classroom`, `Ambiguous class`, `Session expired`: the **Diagnostics** page gives details |

## Link protocol (9600 baud, 8N1, lines end with `\n`)

`Arduino -> ESP32: 04A1B2C3` then `ESP32 -> Arduino: MSG:Look at camera`, `MSG:Capturing face`, `MSG:Verifying face`, then `OK:Attendance OK` or `ERR:Unknown card`.

## Not verified

Compiled with arduino-cli (Uno: 40% flash, 40% RAM; ESP32-S3 Huge APP: 36%). **Nothing here has been run on a board.** The
server calls are covered by the repository's contract tests (they rebuild the firmware's requests). Not measured: face accuracy, liveness.
Not confirmed: that GPIO 1/2 are free on your exact S3 board (the team's sketch already uses them for the link), the LCD
size and address, the buzzer being active or passive (the Uno uses `tone()`, which suits a passive buzzer; an active one still beeps).
