# Hardware

This folder is for the electronics team. The server already identifies the student from the card UID, checks the open class and course, compares one face with that student's templates, and returns a result code. Firmware shows that result. It does not contain a second attendance implementation, and it must not decide that someone is present because a card was read.

Nothing in this folder has been run on a board. The Arduino sketch was not compiled in this workspace unless the compile note in the project report says otherwise. The ESP32 sketches were not compiled. Do not treat pin numbers that this file marks as proposed as confirmed wiring.

This is not an official Cyprus International University system.

## Architecture

```text
RC522  --SPI-->  Arduino Uno  --serial SCAN line-->  ESP32-WROOM
                                                        |
                                                        | HTTP JSON, header X-Device-Key
                                                        v
                                                   school API
                                                        |
ESP32-CAM  --fresh frame when asked, path unconfirmed--+
```

1. The Arduino reads the MFRC522, normalizes the UID, and sends `SCAN <event_id> <UID>`. It debounces while that card stays in the field. It does not look up a student.
2. The ESP32-WROOM keeps that event id, posts it to `POST /api/v1/device/rfid/scans`, and retries the same id if the network fails.
3. When the server returns `VERIFICATION_PENDING`, the controller shows the waiting text. A picture is a separate step. The server compares it only with the student on that card.
4. The controller lights the green lamp and plays the success beep only when `result_code` is `FACE_VERIFIED` and `attendance_created` is true.
5. The room is the place name on the class. The device is assigned to that class. Firmware does not send a campus, building, or room record.

The laptop page **Local testing** calls the same scan service. It is not a physical device. A device row marked simulation is the laptop stand-in and must not be treated as a connected terminal.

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

## What is confirmed, proposed, and unknown

| Item | Status |
| --- | --- |
| RC522 to Uno pin names above, IRQ unconnected, power from 3.3 V | Pin plan to build from. Level shifting is not confirmed. |
| Serial `SCAN <event_id> <UID>` and `ACK <event_id>` | Defined here for the controller. Not run on a board. |
| HTTP body `device_id`, `event_id`, `card_uid` and header `X-Device-Key` | Implemented on the server. |
| Green only for `FACE_VERIFIED` with `attendance_created` true | Required firmware rule. Not tried on lamps. |
| ESP32-CAM URL, including `/capture` | Unknown. Do not assume `/capture`. |
| ESP32-CAM to ESP32-WROOM UART pins | Proposed only. Not confirmed. |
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

Base URL example: `http://192.168.1.10:8000`. JSON requests use `Content-Type: application/json`.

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

### Poll

`GET /api/v1/device/sessions/{session_id}` with the same key.

Use `state` (`pending` or `completed`), `expires_at`, `image_required`, `result_code`, and `attendance_created`. Poll about every 500 ms. Stop when `state` is `completed`. A session id from another device is HTTP 404.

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

## Auth and duplicates

- Create the device in the dashboard, assign it to the class, and choose **Physical device** for a real board or **Simulation device** for the laptop hub.
- Copy the API key when it is shown. Regenerating it invalidates the previous key. The database keeps a hash.
- `last_seen_at` moves when a device call with that key succeeds. A row that merely exists is not online. The laptop simulator does not move `last_seen_at`.
- The pair `(device, event_id)` is idempotent. Reusing the id returns the original scan result and cannot insert a second attendance row.
- One student can have one attendance row for an open session. A later tap with a new event id returns `ALREADY_MARKED`.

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
