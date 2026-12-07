# Hardware

This folder is for the electronics team. The server already identifies the student from the card UID, checks the open class and course, compares one face with that student's templates, and returns a result code. Firmware shows that result. It does not contain a second attendance implementation, and it must not decide that someone is present because a card was read.

Nothing in this folder has been run on a board and none of the three sketches has been compiled (no Arduino toolchain was available). The backend side of every call is covered by automated tests. Do not treat pin numbers that this file marks as proposed as confirmed wiring.

**Start here for a first bench session: [CONNECT_PHYSICAL.md](CONNECT_PHYSICAL.md)** (step by step, with a gate after every phase).

This is not an official Cyprus International University system.

## Architecture

```text
RC522  --SPI-->  Arduino Uno  --serial SCAN line-->  ESP32-WROOM
                                                        |
                                                        | HTTP JSON, header X-Device-Key
                                                        v
                                                   school API
                                                        |
ESP32-CAM  --UART: controller sends SNAP, camera returns JPEG-->  ESP32-WROOM
```

The controller (not the camera) uploads the frame. The camera never talks to the server.

1. The Arduino reads the MFRC522, normalizes the UID, and sends `SCAN <event_id> <UID>`. It debounces while that card stays in the field. It does not look up a student.
2. The ESP32-WROOM keeps that event id, posts it to `POST /api/v1/device/rfid/scans`, and retries the same id if the network fails.
3. When the server returns `VERIFICATION_PENDING`, the controller shows the waiting text, sends `SNAP` to the ESP32-CAM, checks that the reply is a complete JPEG, and uploads it to `POST /api/v1/device/sessions/{session_id}/image` (up to 3 attempts, same frame). The server compares the face only with the student on that card.
4. The controller lights the green lamp and plays the success beep only when `result_code` is `FACE_VERIFIED` and `attendance_created` is true.
5. The room is the place name on the class. The device is assigned to that class. Firmware does not send a campus, building, or room record.

The laptop page **Local testing** (`/dev/simulate`) sends the same requests to the same `/api/v1/device/...` routes, authenticated by the administrator session plus the header `X-Simulated-Device: <device_id>` instead of a device key. That is accepted only for a device marked **simulation**, only for an administrator, and never when `ENVIRONMENT=production`. It is not a physical device. It does not move `last_seen_at` or `last_heartbeat_at`, so a simulation device never looks online.

## Power and the RC522

| RC522 | Uno |
| --- | --- |
| SDA / SS | D10 |
| SCK | D13 |
| MOSI | D11 |
| MISO | D12 |
| IRQ | not connected |
| GND | GND |
| RST | D9 |
| 3.3V | 3.3V |

The MFRC522 is a 3.3 V part. The Uno's SPI and reset pins are 5 V logic. Connecting those signal pins directly is not safe until someone measures the breakout and confirms its level shifting. This repository does not make that claim.

## ESP32-WROOM controller wiring (TO BE CONFIRMED)

None of these pins has been verified against real boards. They are the values `controller.ino` assumes. Change the constants at the top of the sketch if the real wiring differs.

| Function | ESP32-WROOM GPIO | Status |
| --- | --- | --- |
| Reader link RX (Arduino TX in) | 16 | assumed in the original sketch, unconfirmed |
| Reader link TX (to Arduino RX) | 17 | assumed in the original sketch, unconfirmed |
| Camera link RX (ESP32-CAM U0T in) | 32 | PROPOSAL, TO BE CONFIRMED |
| Camera link TX (to ESP32-CAM U0R) | 33 | PROPOSAL, TO BE CONFIRMED |
| Green LED | 25 | assumed, unconfirmed |
| Red LED | 26 | assumed, unconfirmed |
| Buzzer | 27 | assumed, unconfirmed |
| Character LCD | not implemented | model and pins unknown. The sketch prints `display_message` to the USB serial monitor only |
| Common ground between all three boards | GND | required |

**Voltage.** The Uno is 5 V logic and the ESP32 is 3.3 V. The Uno TX line into the ESP32 needs a divider (for example 1 kΩ / 2 kΩ) or a level shifter. The ESP32 TX into the Uno RX is normally read correctly as high by a 5 V Uno but check on the bench. The MFRC522 is 3.3 V only. Never power it from 5 V. Check the ESP32-CAM supply requirement in its datasheet; many modules brown out on a weak USB supply when the radio and camera run together.

## Pin review against board specifications and source

| Item | Evidence | Status |
| --- | --- | --- |
| RC522 SPI on Uno: SCK D13, MOSI D11, MISO D12 | fixed hardware SPI pins of the ATmega328P Uno | confirmed by the Uno pinout (not by a wired board) |
| RC522 SS D10, RST D9 | chosen in `rfid_reader.ino` (`kSsPin`, `kRstPin`) and consistent with the table above | source-consistent, **TO BE CONFIRMED** on the real wiring |
| Uno `Serial` (pins 0/1) to the controller | the same UART the USB cable uses; unplug the controller wires while uploading | **TO BE CONFIRMED**; a SoftwareSerial pair is an alternative |
| ESP32-WROOM UART2 RX 16 / TX 17 | the ESP32 core's default `Serial2` pins | default pins, wiring **TO BE CONFIRMED** |
| ESP32-WROOM UART1 on GPIO 32 / 33 | 32 and 33 are ordinary output-capable GPIOs (not input-only 34-39, not flash 6-11, not strapping 0/2/5/12/15) | valid choice, **PROPOSAL, TO BE CONFIRMED** |
| LEDs GPIO 25 / 26, buzzer GPIO 27 | ordinary output GPIOs; chosen in `controller.ino` | **TO BE CONFIRMED** (series resistors for the LEDs; a buzzer may need a transistor) |
| ESP32-CAM camera pin map (`camera_node.ino`) | matches the widely published AI-Thinker map (PWDN 32, XCLK 0, SIOD 26, SIOC 27, D0-D7 5/18/19/21/36/39/34/35, VSYNC 25, HREF 23, PCLK 22) | not cross-checked against the schematic of the boards you hold: **TO BE CONFIRMED** |
| ESP32-CAM UART0 (U0T GPIO1 / U0R GPIO3) to the controller | the pins the module exposes; they are also the programming/log pins | **TO BE CONFIRMED**; the boot log appears on this UART, and GPIO0 must be free at power-up |
| 5 V vs 3.3 V | MFRC522 is 3.3 V; ESP32 GPIO is 3.3 V and **not 5 V tolerant**; Uno logic is 5 V | divider or level shifter on every Uno-TX-to-ESP32 line is **required**, not yet built |

Electrical safety checklist before first power-up: common ground between all boards; the MFRC522 on 3.3 V only; a divider (for example 1 kΩ + 2 kΩ) on Uno TX to ESP32 RX; the ESP32-CAM on a supply that can deliver its peak current (a weak USB port causes resets); LEDs with series resistors; nothing from the Uno 5 V rail to any ESP32 GPIO.

## What is confirmed, proposed, and unknown

| Item | Status |
| --- | --- |
| RC522 to Uno pin names above, IRQ unconnected, power from 3.3 V | Pin plan to build from. Level shifting is not confirmed. |
| Serial `SCAN <event_id> <UID>` and `ACK <event_id>` | Defined here for the controller. Not run on a board. |
| HTTP body `device_id`, `event_id`, `card_uid` and header `X-Device-Key` | Implemented on the server. |
| Green only for `FACE_VERIFIED` with `attendance_created` true | Required firmware rule. Not tried on lamps. |
| ESP32-CAM serving `/capture` over HTTP | Unknown. Do not assume it. The tested path is UART `SNAP` plus controller upload. |
| ESP32-CAM to ESP32-WROOM UART pins | Proposed only (GPIO 32/33 on the controller). Not confirmed. |
| Camera `Serial` (UART0) at 115200 | The ESP32-CAM prints a boot log on the same UART. The controller discards anything that is not a `JPEG <n>` header, but a garbled boot line right after reset can cost one capture. Not run on hardware. |
| HTTPS with CA validation in the sketch | Written. Backend side tested over TLS with OpenSSL. Not compiled, not run on a board. |
| Heartbeat `POST /api/v1/device/heartbeat` | Implemented on the server and tested over real HTTP. Controller sends it every 30 s. Not run on a board. |
| Character LCD model and its pins | Unknown. The server sends a short `display_message`. |
| LED and buzzer pins in the controller sketch | Placeholders. Unconfirmed. |
| Whether a 5 V supply is allowed on the camera board | Unknown until the board datasheet is checked. |

## Serial protocol

Details and the lamp table are in [protocol/README.md](protocol/README.md).

Reader to controller, 115200 8N1:

```text
SCAN e17-4 A3B2914C
```

Controller to reader, after it accepts the line for retry (not after attendance):

```text
ACK e17-4
```

The older PC line `RFID:<uid>` is a different adapter. It is not this sketch, and it also does not mark attendance.

## HTTP contract

Production base URL: `https://attendance.example.org` (HTTPS only, see the next section). A bench-only example is `http://192.168.1.10:8000`. JSON requests use `Content-Type: application/json`.

Every device call sends:

```http
X-Device-Key: <secret shown once when the device was created>
```

The server stores only a hash. A missing or wrong key is HTTP 401 with no result code. A `device_id` that does not match the key is HTTP 403. Do not put the key in the browser or in git. Copy `esp32-controller/config.example.h` to `config.h` on the flash machine. `config.h` is gitignored.

### Scan

`POST /api/v1/device/rfid/scans`

```json
{
  "device_id": "classroom-node-01",
  "event_id": "e17-4",
  "card_uid": "A3B2914C"
}
```

There is no timestamp field. `scanned_at` in the response is the server UTC clock and is the official time. `card_uid` may contain separators; the server removes them and uppercases the value.

A known active card for an active student who is in the open class and enrolled in that course returns `VERIFICATION_PENDING`, a `session_id`, and `attendance_created: false`. The scan does not take a picture and does not mark anyone present. Opening a session on the server also marks nobody present.

Dummy bodies are in [examples/](examples/).

### Heartbeat

`POST /api/v1/device/heartbeat` with body `{}` and the device key. Reply `{"recorded": true, ...}`. This is the only thing that moves `last_heartbeat_at`, which the System diagnostics page uses to say whether a physical device has been heard from recently. A simulation device never moves it.

### Poll

`GET /api/v1/device/sessions/{session_id}` with the same key.

Use `state` (`pending` or `completed`), `expires_at`, `image_required`, `result_code`, and `attendance_created`. Poll about every 500 ms. Stop when `state` is `completed`. A session id from another device is HTTP 404.

### Camera link (ESP32-WROOM to ESP32-CAM), UART1

```text
controller -> camera:  SNAP\n
camera -> controller:  JPEG <byte_count>\n<byte_count raw bytes>\nEND\n     success
camera -> controller:  CAMERA_ERROR\n                                        failure
```

The controller accepts a frame only if the byte count is within its RAM guard (60000 bytes), the data starts `FF D8` and ends `FF D9`, and every byte arrives before the timeout. Anything else is treated as `CAMERA_ERROR` and nothing is uploaded or stored. The sketch uploads the bytes with the multipart file name `frame.jpg`. The server rejects an upload whose file name does not end in `.jpg`, `.jpeg` or `.png`, so do not change that name.

### Picture

Verified software path: `POST /api/v1/device/sessions/{session_id}/image` with multipart field `image`. JPEG or PNG, at most 5 MB unless the school changed `MAX_IMAGE_BYTES`. The server checks the type, decodes the bytes, requires one face of the minimum size and quality, compares it only with that student's templates, and does not keep the file.

`POST /api/v1/device/sessions/{session_id}/capture` is optional. The server waits, then GETs the URL saved on that device. It allows only `http` and `https`, blocks link-local addresses, metadata hosts, file URLs, and other schemes, and can be limited to `CAMERA_ALLOWED_HOSTS` when that list is set. `usb://` is a camera on the server machine, not the ESP32. `/capture` is not a confirmed ESP32-CAM path. Leave the device camera URL empty until a real JPEG has been fetched from the URL the firmware actually serves.

Scan and image routes are rate-limited per device. HTTP 429 means wait and retry the same event id. It is not attendance.

## Result codes

| `result_code` | Typical `display_message` | `attendance_created` |
| --- | --- | --- |
| `VERIFICATION_PENDING` | `Look at camera` | false |
| `FACE_VERIFIED` | `Attendance OK` | true only for the saved row |
| `ALREADY_MARKED` | `Already marked` | false |
| `STUDENT_NOT_FOUND` | `Unknown card` | false |
| `STUDENT_NOT_ENROLLED` | `Not enrolled` | false |
| `NO_ACTIVE_SESSION` | `No open session` | false |
| `SESSION_CLOSED` | `Session closed` | false |
| `SESSION_EXPIRED` | `Session expired` | false |
| `FACE_MISMATCH` | `Face mismatch` | false |
| `NO_FACE_TEMPLATE` | `No enrolled face` | false |
| `NO_FACE_DETECTED` | `No face detected` | false |
| `MULTIPLE_FACES_DETECTED` | `Multiple faces` | false |
| `CAMERA_ERROR` | `Camera error` | false |
| `CLASSROOM_MISMATCH` | `Wrong classroom` | false |
| `AMBIGUOUS_SESSION` | `Ambiguous class` | false |
| `DEVICE_ERROR` | `Device error` | false |

`NETWORK_ERROR` is not in this list. The controller uses it locally when DNS, the socket, or the HTTP client fails before a response. Blink the red lamp, play the failure beep, show `Network error`, and retry the same `event_id`. Do not store a local present mark.

## LCD, LED, and buzzer

Python does not drive pins. The controller maps the server fields:

| Situation | LCD | Green | Red | Buzzer |
| --- | --- | --- | --- | --- |
| `VERIFICATION_PENDING` | `display_message` | off | off | short waiting beep |
| `FACE_VERIFIED` and `attendance_created` true | `display_message` | on for a few seconds | off | success beep |
| `ALREADY_MARKED` | `display_message` | off | off | short neutral beep |
| Any other completed code | `display_message` | off | on for a few seconds | failure beep |
| `NETWORK_ERROR` (local) | `Network error` | off | blink | failure beep |

The LCD part number is unknown. `display_message` is short enough for one 16-character line.

## HTTPS between the controller and the server

**Production devices must use `https://`.** The device key is a bearer secret; over plain HTTP anyone on the Wi-Fi can read it and impersonate the terminal.

How it works in `esp32-controller/controller.ino`:

- `SERVER_BASE` in `config.h` starts with `https://`. The sketch uses `WiFiClientSecure` with `setCACert(ROOT_CA_PEM)`. The **certificate chain and the host name** are verified on every connection. The sketch never calls `setInsecure()`, and a test (`backend/tests/test_firmware_contract.py`) fails if that call ever appears in code.
- There is **no fallback to http.** If the TLS handshake fails (unknown CA, wrong host name, expired certificate, wrong clock) the request fails, the controller treats it as `NETWORK_ERROR` (red blink, failure beep, `Network error`), retries the same `event_id` later, and prints only the numeric code and the TLS error text to the USB serial monitor. It never prints the device key.
- **Clock:** certificates are only valid in a date range, so the controller sets its clock from `NTP_SERVER` before the first https request and refuses to send until it has. If the campus network blocks `pool.ntp.org`, set `NTP_SERVER` to the campus NTP server.
- **CA certificate:** paste the PEM of the root (or issuing) CA that signed the server certificate into `ROOT_CA_PEM`. It is a public certificate, not a secret. Confirm its fingerprint on the CA's own website. Public CAs rotate roots rarely but they do; a campus CA is under your control. Plan for the CA changing: the controller must be reflashed with the new CA before the old one expires. **Open limitation:** there is no over-the-air CA update in this firmware.
- `ALLOW_INSECURE_HTTP 1` exists for a closed bench network only. It is commented out in `config.example.h`, is refused for any `https://` URL, and must never be in a classroom build.

Server side: run uvicorn bound to `127.0.0.1:8000` behind a reverse proxy that terminates TLS (example: `deploy/Caddyfile.example`). The API sends `Strict-Transport-Security` when `ENVIRONMENT=production`.

**Key handling.** The device key is shown once when the device is created or regenerated, and only its SHA-256 hash is stored. It lives in `config.h` on the flashing laptop (gitignored) and in the board's flash. Anyone with physical access to the board can read flash, so a key is only as safe as the room: use one key per device, never share keys, and treat a lost or tampered board as compromised.

**Key rotation** (no overlap period exists: regenerating invalidates the old key immediately):
1. Devices page → the device → regenerate key, copy the new key.
2. Edit `config.h` on the flashing laptop, reflash that board. Until it is flashed it receives HTTP 401 and shows an error; it does not mark anyone.
3. If a board is lost or suspected compromised, regenerate (or deactivate) its key at once. A deactivated device gets HTTP 401.

**Development vs production networking**

| | Bench / development | Production |
| --- | --- | --- |
| URL | `http://<laptop-ip>:8000` with `ALLOW_INSECURE_HTTP 1`, or https with a self-made CA | `https://<name>` with a CA-signed certificate |
| Network | closed bench Wi-Fi or a direct link, no other users | campus VLAN dedicated to terminals, firewall allows only the server's 443 |
| Key | throw-away device row | real key, rotated on loss |
| Browser camera | `http://localhost` is allowed by browsers | https required |

What is verified and what is not: the backend serving the device protocol over TLS with chain and host-name checking, refusal of an unknown CA, a wrong host name and an expired certificate, and refusal of plain http to the TLS port are tested with a Python/OpenSSL client (`backend/tests/test_tls.py`). **NOT TESTED:** that the ESP32's mbedTLS stack accepts the real certificate chain, the heap needed for TLS plus a 60 KB JPEG on an ESP32 (this is a real risk: TLS needs tens of KB of RAM, so the frame may have to be smaller, `FRAMESIZE_QVGA`, or streamed), and certificate expiry behaviour on a board.

## Auth and duplicates

- Create the device in the dashboard, assign it to the class, and choose **Physical device** for a real board or **Simulation device** for the laptop hub.
- Copy the API key when it is shown. Regenerating it invalidates the previous key. The database keeps a hash.
- `last_seen_at` moves when a device call with that key succeeds. A row that merely exists is not online. The laptop simulator does not move `last_seen_at`.
- The pair `(device, event_id)` is idempotent. Reusing the id returns the original scan result and cannot insert a second attendance row.
- One student can have one attendance row for an open session. A later tap with a new event id returns `ALREADY_MARKED`.

## Installing and flashing (Arduino IDE)

Not performed in the build environment. Steps for the electronics team:

1. Install Arduino IDE 2.x. Add the ESP32 board package (Espressif) through Boards Manager. Note the version you use and record it in the testing checklist.
2. Arduino Uno reader: install the `MFRC522` library, open `arduino-rfid/rfid_reader.ino`, select Arduino Uno, upload.
3. ESP32-CAM: open `esp32-camera/camera_node.ino`, select the AI Thinker ESP32-CAM board, put GPIO0 to GND to enter download mode, upload, remove the jumper, reset.
4. ESP32-WROOM controller: copy `esp32-controller/config.example.h` to `config.h`, fill in Wi-Fi, `SERVER_BASE`, `DEVICE_ID`, and the device key shown once on the Devices page. Open `controller.ino`, select the ESP32 Dev Module, upload. `config.h` is gitignored.
5. In the dashboard create the device as **Physical device**, assign it to the class, and copy the key.

## Bench checklist

Mark each line as you test it. Nothing below has been run on hardware by the authors.

| # | Step | Expected | Status |
| --- | --- | --- | --- |
| 0 | Server certificate chain accepted by the controller over https | scan answered with `VERIFICATION_PENDING` | NOT TESTED |
| 1 | Reader sketch compiles | no errors | NOT TESTED |
| 2 | Camera sketch compiles | no errors | NOT TESTED |
| 3 | Controller sketch compiles | no errors | NOT TESTED |
| 4 | Card tapped, serial monitor on reader | `SCAN <id> <UID>` repeats until `ACK` | NOT TESTED |
| 5 | Controller heartbeat | device shows a recent heartbeat on System diagnostics | NOT TESTED |
| 6 | Camera `SNAP` from the serial monitor | `JPEG n`, bytes, `END` | NOT TESTED |
| 7 | Known card, enrolled student, correct face | green lamp and success beep, one attendance row | NOT TESTED |
| 8 | Unknown card | red lamp, `Unknown card` | NOT TESTED |
| 9 | Wrong face | red lamp, `Face mismatch`, no row | NOT TESTED |
| 10 | Unplug Wi-Fi mid-scan, then restore | same `event_id` retried, at most one row | NOT TESTED |
| 11 | Cover the camera | `Camera error`, no row | NOT TESTED |
| 12 | Tap the same card twice | second tap `Already marked`, neutral beep | NOT TESTED |
| 13 | Wrong CA / expired certificate / wrong clock | red blink `Network error`, no row, nothing sent over http | NOT TESTED |
| 14 | Free heap during an https upload of a full frame | upload completes without a reset | NOT TESTED |

What the software side proves without a board: `backend/tests/test_firmware_contract.py` rebuilds the exact scan, heartbeat and multipart upload requests the controller sketch is written to send, and checks the replies the sketch parses. That shows the backend accepts those bytes. It does not show the sketch compiles.

## Compiling (not yet done)

No Arduino toolchain could be installed in the build environment (arduino-cli and PlatformIO were both blocked), so **none of the three sketches has been compiled**. Compiling proves only that the code builds for that board and fits in memory. It proves nothing about wiring, serial timing, Wi-Fi, TLS, the camera or the RFID reader: that is physical testing, listed in the bench checklist below.

Two details that make a naive command fail:

- `arduino-cli` requires the sketch folder name to equal the `.ino` name, and these folders do not (`arduino-rfid/rfid_reader.ino`). The commands below therefore compile **copies in a temporary staging folder**; your repository files are not changed.
- The ESP32 core is not in the default index; it needs the Espressif URL.

Windows PowerShell, from the repository root (the staging folder is new each run; nothing is deleted or overwritten, and your own `config.h` is never touched, the build uses the example):

```powershell
$esp = "https://espressif.github.io/arduino-esp32/package_esp32_index.json"
arduino-cli core update-index --additional-urls $esp
arduino-cli core install arduino:avr
arduino-cli core install esp32:esp32 --additional-urls $esp
arduino-cli lib install "MFRC522"

$stage = Join-Path $env:TEMP ("attendance-sketches-" + (Get-Date -Format yyyyMMdd-HHmmss))
New-Item -ItemType Directory "$stage\rfid_reader", "$stage\controller", "$stage\camera_node" | Out-Null
Copy-Item hardware\arduino-rfid\rfid_reader.ino      "$stage\rfid_reader\rfid_reader.ino"
Copy-Item hardware\esp32-controller\controller.ino   "$stage\controller\controller.ino"
Copy-Item hardware\esp32-controller\config.example.h "$stage\controller\config.h"
Copy-Item hardware\esp32-camera\camera_node.ino      "$stage\camera_node\camera_node.ino"

arduino-cli compile --fqbn arduino:avr:uno      "$stage\rfid_reader"
arduino-cli compile --fqbn esp32:esp32:esp32    "$stage\controller"
arduino-cli compile --fqbn esp32:esp32:esp32cam "$stage\camera_node"
```

| Sketch | Board | FQBN | Library |
| --- | --- | --- | --- |
| `arduino-rfid/rfid_reader.ino` | Arduino Uno | `arduino:avr:uno` | `MFRC522` (SPI is built in) |
| `esp32-controller/controller.ino` | ESP32 Dev Module (WROOM) | `esp32:esp32:esp32` | none beyond the core (`WiFi`, `WiFiClientSecure`, `HTTPClient`) |
| `esp32-camera/camera_node.ino` | AI Thinker ESP32-CAM | `esp32:esp32:esp32cam` | none beyond the core (`esp_camera.h`) |

Record the ESP32 core version that compiled (`arduino-cli core list`) next to the result. If a compile fails, send the first error line: do not edit pins to make it pass. To flash later, replace `compile` with `upload -p COMx` and use your real `config.h` (copy `config.example.h` to `config.h` beside `controller.ino` in the staging copy and fill it in, or flash from the Arduino IDE).

## Operational workflow

1. Administrator creates the academic data, students, enrollments and RFID cards; enrols each student's face on **Face enrollment**.
2. Administrator registers the device (**Physical**), assigns it to the section, copies the key into `config.h`, flashes the controller.
3. Lecturer opens an attendance session for the section. Opening it marks nobody present.
4. Student taps the card. Controller posts the scan; server answers `VERIFICATION_PENDING`.
5. Controller sends `SNAP`, uploads the JPEG. Server compares the face with that student only.
6. Green lamp and success beep only for `FACE_VERIFIED` with `attendance_created: true`. Anything else is red or neutral.
7. Lecturer closes the session; later scans return `SESSION_CLOSED`.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| HTTP 401 on every call | wrong or regenerated device key, or the device row is deactivated |
| HTTP 403 | `DEVICE_ID` does not match the key |
| `NO_ACTIVE_SESSION` | no open session for the section the device is assigned to |
| `STUDENT_NOT_ENROLLED` | student has no active enrollment in that course |
| `CAMERA_ERROR` | no `JPEG n` reply on the camera UART, wrong baud or pins, truncated frame, or upload file name not `.jpg` |
| Garbage on the camera link right after reset | ESP32-CAM boot log shares UART0; wait for it to finish before the first `SNAP` |
| Reader repeats `SCAN` forever | the controller never sent `ACK <event_id>`: check the Uno TX to ESP32 RX level shifting and common ground |
| Device shows offline | no heartbeat in the last minutes; simulation devices never show online |
| ESP32-CAM resets when sending | weak 5 V supply (brown-out) |
| HTTP 429 | rate limit; wait and retry the same `event_id` |

## Files

```text
hardware/
  README.md                 this page
  arduino-rfid/rfid_reader.ino
  esp32-controller/controller.ino
  esp32-controller/config.example.h
  esp32-camera/camera_node.ino
  protocol/README.md
  examples/                 dummy JSON only
```

Server contract for the same calls: [../docs/device-communication-protocol.md](../docs/device-communication-protocol.md). Laptop stand-in: [../docs/testing-hub.md](../docs/testing-hub.md).
