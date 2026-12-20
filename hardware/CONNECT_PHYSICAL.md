# Connect the physical terminal: step by step

Follow the phases in order. Every phase ends with a **gate**: a check you can see with your own eyes. Do not start the next phase until the gate passes. If a gate fails, stop and use the troubleshooting table at the end instead of changing pins or code.

> **Honest status.** The server side (device routes, TLS, scan and image contract, session rules) is covered by automated tests. **None of the three sketches has been compiled or run on a board by the authors, and no wiring below has been verified on real hardware.** Pins marked *proposal* are the values the sketches assume; confirm them against your boards. This is a checklist for your first bench session, not a claim that the terminal works.
>
> Reference files: pin tables and the full HTTP contract are in [README.md](README.md); the serial lines are in [protocol/README.md](protocol/README.md).

## What you need

| Part | Note |
| --- | --- |
| Arduino Uno + USB cable | reads the card |
| RC522 (MFRC522) module + card/tag | **3.3 V only** |
| ESP32-WROOM dev board (30/38 pin) + USB cable | the controller; talks to the server |
| ESP32-CAM (AI-Thinker) + a USB-serial programmer (FTDI/CP2102, 3.3 V logic) or its programming base | camera; has no USB of its own |
| 2 resistors for a divider (for example 1 kΩ and 2 kΩ) or a 5 V→3.3 V level shifter | Uno TX → ESP32 RX **must not be direct** |
| 2 LEDs (green, red) + 2 resistors (220–330 Ω), active or passive buzzer | feedback |
| Breadboard, jumper wires | |
| A stable 5 V supply for the ESP32-CAM (at least 1 A) | USB ports often brown it out |
| Laptop on the same Wi-Fi network as the terminal | runs the server and the Arduino tools |
| Character LCD | **not implemented.** The model is unknown, so the controller prints `display_message` to the USB serial monitor only. |

## Phase 0. Safety rules (read once)

1. Common ground between all boards.
2. The RC522 goes on **3.3 V**. Never on 5 V.
3. ESP32 pins are **not 5 V tolerant**. Every wire from a 5 V Uno output into an ESP32 input goes through the divider or level shifter.
4. Never connect the Uno 5 V rail to any ESP32 GPIO.
5. Disconnect the Uno's pin 0/1 wires from the controller while uploading to the Uno (they share the USB UART).
6. Power the ESP32-CAM from the supply, not from the programmer, when it runs with Wi-Fi/camera.

## Phase 1. Prepare the server (laptop, PowerShell)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1

# 1. Back up first. This never touches the original except to read it.
python -m app.scripts.backup_db backup
python -m app.scripts.backup_db verify .\data\backups\<the-file-just-created>.db

# 2. Models for real face recognition (needs internet; see docs/practical-validation-guide.md section 4)
python -m app.scripts.download_models models

# 3. Only if the preflight says the database is behind. Rehearse on a copy first:
python -m app.scripts.backup_db rehearse
python -m alembic upgrade head

# 4. Check the server configuration
python -m app.scripts.preflight
```

`preflight` is read-only. Fix every `FAIL`. For a **bench** session on a closed network `WARN` lines for HTTP/simulator/SQLite are acceptable; for a classroom install they are not (see Phase 9).

Run the API so the terminal can reach it (bench; on the real server use the Caddy/HTTPS setup in `deploy/Caddyfile.example`):

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
ipconfig   # note the laptop's IPv4 address, for example 192.168.1.10
```

Allow inbound TCP 8000 for the **Private** network profile in Windows Firewall (only on a closed bench network).

**Gate 1:** from a phone on the same Wi-Fi, `http://<laptop-ip>:8000/api/v1/health` answers. If not, it is the firewall or a different network, not the terminal.

## Phase 2. Rehearse with the laptop simulator

Do this before any wiring. It proves the data is right, so a later failure is a hardware problem.

1. Start the frontend (`npm run dev` in `frontend`) and sign in as the administrator.
2. Students: a student with a **card**, a **class**, a **course** and an **enrolled face** (student page → Save face, consent ticked).
3. Local testing: open the lesson (the timetable does it by itself during a slot; otherwise Lessons… → manual session). Drag the student's card onto the reader. The camera popup counts 3-2-1 and the result must be **Attendance recorded**. Drag an unregistered card: **Unknown card**.

**Gate 2:** one verified attendance row exists and a wrong card is rejected. Only now move to hardware.

## Phase 3. Register the physical device

1. Devices → add device: choose **Physical device** (not Simulation), assign it to the class/room used in the lesson, and give it an id such as `classroom-node-01`.
2. **Copy the device key now.** It is shown once and only its hash is stored. Regenerate it later if lost.

**Gate 3:** the Devices page lists the device as Physical, assigned to the right class. It shows *offline*: correct, nothing has called yet.

## Phase 4. Compile all three sketches (no hardware needed)

Use the staging commands in [README.md → Compiling](README.md#compiling-not-yet-done). Expected: three successful compiles.

**Gate 4:** three compiles succeed. Record `arduino-cli core list` output. If one fails, send the first error line; do not edit pins to make it pass.

## Phase 5. Test each board alone

### 5A. RC522 + Arduino Uno

Wire (Uno ↔ RC522): D10→SDA/SS, D13→SCK, D11→MOSI, D12→MISO, D9→RST, 3.3V→3.3V, GND→GND, IRQ not connected. The Uno's 5 V SPI/reset pins into a 3.3 V part must be confirmed safe for your breakout (see README); if unsure use a level shifter on SDA, SCK, MOSI and RST.

Upload `arduino-rfid/rfid_reader.ino`, open the serial monitor at 115200.

**Gate 5A:** tapping a card prints `SCAN <event_id> <UID>` with the UID in uppercase hex. The line repeats while the card stays, until an `ACK` arrives (it will not yet; that is expected). Compare the UID with the one registered on the student's RFID card.

### 5B. ESP32-CAM alone

Programming: GPIO0 to GND, reset, upload `esp32-camera/camera_node.ino` (board *AI Thinker ESP32-CAM*), remove the GPIO0 jumper, reset. In a serial monitor at 115200 type `SNAP` + Enter.

**Gate 5B:** the reply is `JPEG <n>`, then bytes, then `END` (the monitor shows binary noise). Replying `CAMERA_ERROR` means camera wiring/power. Reset logs at boot are normal; wait for them to finish.

### 5C. ESP32-WROOM controller alone (no reader, no camera)

```powershell
cd hardware\esp32-controller
Copy-Item config.example.h config.h
notepad config.h
```

Fill in `WIFI_SSID`, `WIFI_PASSWORD`, `DEVICE_ID`, `DEVICE_API_KEY` (from Phase 3). For the first bench run use `SERVER_BASE "http://<laptop-ip>:8000"` and uncomment `#define ALLOW_INSECURE_HTTP 1`. **Never ship that line.** `config.h` is gitignored. Upload `controller.ino` (board *ESP32 Dev Module*), serial monitor 115200.

**Gate 5C:** the serial monitor shows Wi-Fi connected and no request failures; within a minute the Devices page shows the device with a recent heartbeat (System diagnostics → Physical terminals). If the key is wrong you will see HTTP 401.

## Phase 6. Join the boards

Proposed pins (confirm them): Uno TX → **divider** → ESP32-WROOM GPIO16 (RX2); ESP32-WROOM GPIO17 (TX2) → Uno RX; ESP32-WROOM GPIO32 (RX) ← ESP32-CAM U0T, GPIO33 (TX) → ESP32-CAM U0R; green LED GPIO25, red LED GPIO26, buzzer GPIO27 (through resistors / transistor as required). Common ground for all. If your wiring differs, change the constants at the top of `controller.ino`, not the other way round.

**Gate 6:** tap a card with the controller connected: the reader's serial monitor now shows `ACK <event_id>` and the repeating stops; the controller's monitor shows the scan being posted.

## Phase 7. First end-to-end on the bench

1. Make sure the lesson is open for the device's class (Local testing header shows *Lesson open*).
2. Tap the enrolled student's card. Expected controller behaviour: `Look at camera` shown, a frame captured, uploaded, then the result.
3. Run the table below, one row at a time, and write down what you saw.

| # | Action | Expected |
| --- | --- | --- |
| 1 | Enrolled student, correct face | green lamp, success beep, one attendance row |
| 2 | Same card again | `Already marked`, no second row |
| 3 | Unregistered card | red, `Unknown card` |
| 4 | Enrolled card, a different person's face | red, `Face mismatch`, no row |
| 5 | Student not enrolled in this course | red, `Not enrolled`, camera not used |
| 6 | Stop the lesson on Local testing, tap | `Session closed` |
| 7 | Reopen the lesson, tap an unmarked student | works |
| 8 | Cover the camera | `Camera error`, no row |
| 9 | Switch the laptop Wi-Fi off mid-scan, then on | same event retried, at most one row |

**Gate 7:** rows 1–9 match. Attendance appears in the browser's Attendance page for the right student.

## Phase 8. Switch to HTTPS (required for classrooms)

1. Put the server behind TLS (`deploy/Caddyfile.example`) with a certificate for the real host name.
2. In `config.h`: `SERVER_BASE "https://<host name>"`, **remove** `ALLOW_INSECURE_HTTP`, paste the CA certificate PEM into `ROOT_CA_PEM`, set `NTP_SERVER` (campus NTP if `pool.ntp.org` is blocked). Reflash.
3. Repeat Phase 7 rows 1 and 3.

**Gate 8:** attendance works over https. **Known risk, not yet tested on a board:** TLS plus a full JPEG may exhaust ESP32 memory. If the controller resets during upload, lower the camera frame size (for example QVGA) in `camera_node.ino` before anything else.

## Phase 9. Go live

On the server:

```powershell
python -m app.scripts.backup_db backup
python -m app.scripts.preflight
```

Required: **no FAIL**, `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `DEV_RFID_SIMULATION=false`, an HTTPS-only `CORS_ORIGINS`, migrations at head, models installed. Then:

- Use **one key per terminal**; regenerate a key at once if a board is lost (the old key stops working immediately).
- Put terminals on their own VLAN; only the server's 443 should be reachable.
- Schedule `deploy/backup.sh` (or `backup_db backup`) and also back up the `profile_photos` folder next to the database and the `FACE_EMBEDDING_KEY`; without the key the photos and face templates cannot be read.
- Measure the face threshold on consented photos from your own students before relying on it (`docs/face-recognition.md`); 0.363 is a library default, and there is **no liveness check**, so a printed photo can fool the face step.
- Check **System diagnostics** weekly: a terminal that stops sending heartbeats shows as offline.

## Troubleshooting

| Symptom | Look at |
| --- | --- |
| Reader never prints `SCAN` | RC522 power is 3.3 V? SS/RST pins? Card type? Re-seat SPI wires |
| `SCAN` repeats forever | controller not answering `ACK`: Uno TX→ESP32 RX path (divider), common ground, baud 115200 |
| HTTP 401 | wrong/regenerated key or device deactivated |
| HTTP 403 | `DEVICE_ID` differs from the registered id |
| `NO_ACTIVE_SESSION` | no open lesson for that device's class; check the Local testing header |
| `STUDENT_NOT_ENROLLED` | student not in the class + course (Students → student page → Class and course) |
| `NO_FACE_TEMPLATE` | no enrolled face for that student |
| `CAMERA_ERROR` | UART pins/baud to the ESP32-CAM, supply brown-out, truncated frame |
| `Network error` repeating | Wi-Fi, firewall, wrong host name or clock (https), CA certificate |
| ESP32-CAM resets when it sends | power supply too weak |
| HTTP 429 | wait and retry; rate limit |

## What is verified, what is not

| Item | Status |
| --- | --- |
| Server routes, session rules, idempotent events, TLS handling (with a Python client) | tested automatically |
| Laptop simulator through the same device routes | tested (browser end-to-end with a fake camera) |
| `preflight` checks | unit-tested logic; run once against an unmigrated database |
| Sketches compile | **NOT TESTED** |
| Pin assignments, level shifting, LED/buzzer wiring | **NOT TESTED / unconfirmed** |
| Serial protocol between the boards | **NOT TESTED on boards** |
| ESP32-CAM image quality in a classroom, light, distance | **NOT TESTED** |
| TLS handshake and memory on the ESP32 | **NOT TESTED** |
| Face accuracy (FAR/FRR) and liveness | **NOT MEASURED / not implemented** |
| LCD | **NOT IMPLEMENTED** (serial monitor only) |

Mark the bench checklist in [README.md](README.md#bench-checklist) as you go and keep the results with the date and the board/core versions.

## Variant: Uno + RC522 + LCD 20x4 (I2C) + ESP32-S3-CAM (OV3660)

This is the parts list of the current build. NOT COMPILED, NOT RUN on real boards.
A narrated walkthrough is in `docs/hardware-connection-guide.mp4`.

- Uno: `arduino-rfid/rfid_reader.ino` (libraries MFRC522 and LiquidCrystal I2C). RC522 on D10/D13/D11/D12/D9, LCD on A4 (SDA) and A5 (SCL), LCD address 0x27 or 0x3F (scan, do not guess).
- Uno <-> ESP32-S3 uses the Uno hardware serial pins D1 (TX) and D0 (RX), 115200 8N1. D1 -> 1k in series / 2k to GND -> S3 RX. S3 TX -> D0 directly. Common GND. Unplug D0 and D1 while uploading to the Uno.
- ESP32-S3: `esp32-controller/controller.ino` with `#define USE_ONBOARD_CAMERA 1` in `config.h`, and `camera_pins.h` copied from `camera_pins.example.h` with the numbers from YOUR board's documentation. `kReaderRxPin` / `kReaderTxPin` (and the lamp and buzzer pins) in `controller.ino` are proposals: set them to free pins on your board.
- The controller writes its status text to the Uno as `LCD 2 <text>` and the Uno shows it on row 2. The hardware has no 3-2-1 countdown: capture follows "Look at camera" directly.
- Compile check (arduino-cli, no board attached): the Uno sketch builds (MFRC522 1.4.12, LiquidCrystal I2C 1.1.2, 28% flash); the ESP32-S3 sketch builds with esp32 core 4.0.0 and PLACEHOLDER camera pins (90% flash with the default partition, 37% with `Huge APP`: choose Partition Scheme `Huge APP`). This proves the code compiles, not your wiring or pins.
- Arduino IDE: add `https://espressif.github.io/arduino-esp32/package_esp32_index.json` under File > Preferences > Additional boards manager URLs, install "esp32 by Espressif Systems", and the libraries MFRC522 and LiquidCrystal I2C. The IDE moves `rfid_reader.ino` / `controller.ino` into a folder of the same name when you open them: accept. Create `config.h` and `camera_pins.h` as extra tabs (tab menu > New Tab). If the Serial Monitor stays empty on a native USB-C ESP32-S3 port, set USB CDC On Boot to Enabled.
