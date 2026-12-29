# Device communication protocol

This document is the contract for the classroom node. Firmware can implement it without reading the Python source. The server stores records and returns codes. The firmware owns the LCD, the red LED, the green LED, and the buzzer.

The LCD is a character LCD, not an OLED. `display_message` is short enough for a 16-character line. Show that string. Branch the lamps and the buzzer on `result_code`, using the table below.

Hardware integration is not complete. Capture URLs, UART wiring, and the ESP32-CAM boot problem are described in [hardware-integration.md](hardware-integration.md). Do not assume a path such as `/capture` until the camera firmware has been verified. The server uses whatever URL was saved for that device.

## Transport

- Base URL: the school server, for example `http://attendance.school.local:8000`.
- JSON requests use `Content-Type: application/json`.
- Image uploads use `multipart/form-data`.
- Every request in this document sends:

```http
X-Device-Key: <secret printed once when the device was created>
```

The server stores only a hash of that secret. If the key is missing or wrong the response is HTTP 401 and there is no result code. If `device_id` does not match the device that owns the key, the response is HTTP 403.

Do not send a student id, a student number, or a face embedding. The body schema rejects unknown fields.

## 1. RFID scan

`POST /api/v1/device/rfid/scans`

```json
{
  "device_id": "classroom-node-01",
  "event_id": "20261204T094000Z-7f3a",
  "card_uid": "A3B2914C"
}
```

- `device_id` is the id configured for this node. It must match the API key.
- `event_id` is chosen by the node. It is unique per physical attempt. It contains no spaces. Reusing it returns the original result and cannot create a second attendance row. A new tap needs a new `event_id`.
- `card_uid` may contain spaces, colons, or dashes. The server trims it, removes separators, and uppercases it. Length is not fixed. `a3:b2-914c` becomes `A3B2914C`.

A known active card for an active student is accepted only when that device's classroom has exactly one attendance session with status `open`, and the student is enrolled in that session's class and course. The server then returns HTTP 200:

```json
{
  "status": "pending",
  "state": "pending",
  "result_code": "VERIFICATION_PENDING",
  "display_message": "Look at camera",
  "session_id": 15,
  "expires_at": "2026-12-04T09:40:30+00:00",
  "attendance_created": false,
  "scanned_at": "2026-12-04T09:40:00+00:00",
  "student_name": "Ada Lovelace",
  "student_number": "S100",
  "enrolled": true,
  "school_class_code": "cu111",
  "course_name": "Computer Networks",
  "room_name": "Lab 2",
  "face_verification_required": true,
  "image_required": true,
  "face_enrolled": true
}
```

`state` is the same word as `status` (`pending` or `completed`). `student_name` and `student_number` are present when the card is known. They are display fields. The response has no embedding and no photo. `enrolled` says whether that student is in the open class and its course. `school_class_code`, `course_name`, and `room_name` describe that session when one was resolved. `face_verification_required` and `image_required` are true only while the server is still waiting for one picture. `attendance_created` is true only when a row was stored.

`scanned_at` is an additive field. Older firmware can ignore it. It is the server UTC time of this RFID request. The device must not send a timestamp, and a device clock is not accepted. A replay of an event stored before this field existed may omit `scanned_at` or send `null`.

An unknown card, an inactive card, or an inactive student:

```json
{
  "status": "completed",
  "result_code": "STUDENT_NOT_FOUND",
  "display_message": "Unknown card",
  "session_id": null,
  "expires_at": null,
  "attendance_created": false,
  "scanned_at": "2026-12-04T09:40:00+00:00",
  "student_name": null,
  "student_number": null,
  "enrolled": null,
  "face_verification_required": false,
  "image_required": false
}
```

A device that is not assigned to a classroom returns `DEVICE_ERROR` with `display_message` `No classroom`. If the classroom has no open session, the code is `NO_ACTIVE_SESSION`. If today's session in that room is already closed, the code is `SESSION_CLOSED`. If the student is not in that class and course, the code is `STUDENT_NOT_ENROLLED`. The server does not guess a course. No attendance row is created in any of these cases.

The scan body has no timestamp. The server records `rfid_scanned_at` from its own UTC clock when the request is processed and returns that instant as `scanned_at`. That value is the official attendance time. A device clock is not accepted.

The scan itself does not take a picture. Wait until you have shown `Look at camera`, then capture.

## 2. Poll

`GET /api/v1/device/sessions/{session_id}`

Send the same `X-Device-Key`. The JSON shape is the same as the scan response. Read `state` (`pending` or `completed`), `expires_at`, `image_required`, `result_code`, and `attendance_created`. `image_required` is true only while the session is still waiting for a picture. Poll about every 500 ms. Stop when `state` is `completed`. A session id from another device returns HTTP 404.

Polling after `expires_at` completes the session as `SESSION_EXPIRED` if it was still pending.

Scan and image calls are rate-limited per device. HTTP 429 means wait for `Retry-After` and send the same `event_id` again. It does not create attendance.

## 3. Submit the face image

The verified software path is an image upload. Do not assume an ESP32-CAM board serves `/capture` or any other path. Each device row has its own `camera_capture_url`. That URL is unconfirmed until the firmware is flashed and a JPEG has been fetched from the URL the board actually serves. Leave it empty until then.

Choose one of the two options. Do not do both for the same attempt unless the first one failed before the session completed.

### Option A — the node uploads a JPEG (verified software path)

Wait at least the configured camera delay after showing `Look at camera`. The default delay is 800 ms. Do not capture in the same instant as the card read.

`POST /api/v1/device/sessions/{session_id}/image`

Header: the same `X-Device-Key`.

- Multipart field name: `image`
- Content: a JPEG (`image/jpeg`) or PNG (`image/png`) of the person at the node
- Filename extension, when present, must be `.jpg`, `.jpeg`, or `.png`. The bytes must actually be JPEG or PNG. The filename is not trusted by itself
- Maximum size: 5 MB (`MAX_IMAGE_BYTES`, default 5000000) unless the school changed the setting
- The server checks the type, decodes the bytes, and does not keep the file
- A corrupt file, an unsupported type, or an empty body completes the session as `CAMERA_ERROR` with `display_message` `Invalid image`. No attendance row is created
- A body over the size limit is HTTP 413, or `CAMERA_ERROR` / `Image too large` when the decoder rejects it

### Option B — the server fetches a configured camera URL (not verified on hardware)

`POST /api/v1/device/sessions/{session_id}/capture`

No body. The server waits the configured delay, then sends HTTP GET to this device's `camera_capture_url`, with the configured timeout (default 8 seconds, `CAMERA_TIMEOUT_SECONDS`). If that URL is empty, the result is `CAMERA_ERROR` and `display_message` is `Camera not configured`. This path has been exercised in software with a fake camera. It has not been run against an ESP32-CAM.

Both options return the same status JSON as the scan. `attendance_created` is true only for a saved `FACE_VERIFIED` row.

The capture request reads only the URL stored on that device. The server accepts `http` and `https`, rejects file URLs and other schemes, and rejects link-local and metadata hosts. When `CAMERA_ALLOWED_HOSTS` is set, the hostname must be in that list. Redirects are not followed. `usb://` is a camera attached to the server machine, not the ESP32. `/capture` is still not a confirmed ESP32-CAM path.

Verification window: `expires_at` is absolute UTC. The default window is 30 seconds (`VERIFICATION_SESSION_SECONDS`, allowed range 5 to 300). An image that arrives after `expires_at` completes as `SESSION_EXPIRED`.

Recommended client timeouts: 10 seconds for scan and poll, 15 seconds for image upload or capture, because the server may wait on the camera. The verification window and the HTTP timeout are different clocks.

## 4. Result codes

| `result_code` | Typical `display_message` | Attendance |
| --- | --- | --- |
| `VERIFICATION_PENDING` | `Look at camera` | no |
| `FACE_VERIFIED` | `Attendance OK` | yes, one row |
| `ALREADY_MARKED` | `Already marked` | no new row |
| `STUDENT_NOT_FOUND` | `Unknown card` | no |
| `FACE_MISMATCH` | `Face mismatch` | no |
| `NO_FACE_TEMPLATE` | `No enrolled face` | no |
| `NO_FACE_DETECTED` | `No face detected`, `Face too small`, or `Poor face image` | no |
| `MULTIPLE_FACES_DETECTED` | `Multiple faces` | no |
| `CAMERA_ERROR` | `Camera error`, `Invalid image`, `Image too large`, or `Camera not configured` | no |
| `SESSION_EXPIRED` | `Session expired` | no |
| `DEVICE_ERROR` | `Device error` or `No classroom` | no |
| `NO_ACTIVE_SESSION` | `No open session` | no |
| `STUDENT_NOT_ENROLLED` | `Not enrolled` | no |
| `SESSION_CLOSED` | `Session closed` | no |
| `CLASSROOM_MISMATCH` | `Wrong classroom` | no |
| `AMBIGUOUS_SESSION` | `Ambiguous class` | no |

`FACE_MISMATCH` means a face was compared with this card's student and did not match. The server does not search other students. `NO_FACE_TEMPLATE` means that student has no enrolled face template, so there was nothing to compare. It is not a match and it does not create attendance.

`SESSION_CLOSED` is also returned if the teacher ends the lesson while a face check is still pending. That check does not become a present row. `SESSION_EXPIRED` is different: it means the short verification window ran out.

`NO_FACE_DETECTED` covers an empty frame, a face below the minimum size (default 50 pixels), and a frame rejected for quality. Read `display_message` to tell those apart on the LCD.

A completed session stays completed. Posting another image returns the stored result and does not create a second attendance row.

## 5. LCD, LED, and buzzer

Python does not drive pins. The firmware maps `result_code` to the LCD, the green LED, the red LED, and the buzzer. Show `display_message` on the LCD. Branch the lamps and the buzzer on the code, not on the prose.

Physical firmware must never decide that attendance succeeded on its own. Only `attendance_created: true` from the server means a row was stored. A local timeout, a green lamp, or a successful HTTP connection is not attendance.

| Firmware state | When | Green LED | Red LED | Buzzer |
| --- | --- | --- | --- | --- |
| `PENDING` | `VERIFICATION_PENDING`. Face verification is still required | off | off | optional short prompt |
| `SUCCESS` | `FACE_VERIFIED` and `attendance_created` true | on for a few seconds | off | success pattern |
| `FAILURE` | `FACE_MISMATCH` and the other rejections listed below | off | on for a few seconds | failure pattern |
| `NETWORK_ERROR` | The device cannot reach the server. This is a local firmware state. It is not a server `result_code` and it must not be sent back as one | off | blink | failure pattern |
| `SESSION_CLOSED` | Server code `SESSION_CLOSED` | off | on for a few seconds | failure pattern |
| `STUDENT_NOT_ENROLLED` | Server code `STUDENT_NOT_ENROLLED` | off | on for a few seconds | failure pattern |
| `STUDENT_NOT_FOUND` | Server code `STUDENT_NOT_FOUND` | off | on for a few seconds | failure pattern |

`FAILURE` covers `FACE_MISMATCH`, `NO_FACE_TEMPLATE`, `NO_FACE_DETECTED`, `MULTIPLE_FACES_DETECTED`, `CAMERA_ERROR`, `SESSION_EXPIRED`, `DEVICE_ERROR`, `NO_ACTIVE_SESSION`, `CLASSROOM_MISMATCH`, `AMBIGUOUS_SESSION`, and any other completed code that is not `FACE_VERIFIED`. `ALREADY_MARKED` is not a new success and not a new attendance row: leave both LEDs off and use a short neutral beep. The named rows above are called out so the firmware can show a specific LCD string while still using the red lamp and the failure buzzer.

`NETWORK_ERROR` happens when the socket fails, DNS fails, or the HTTP client times out before a response arrives. Retry the same `event_id`. Do not store a local "present" mark. Do not light the green LED.

While a session is pending, leave both LEDs off so a late red or green lamp is not confused with the previous student.

| Situation | LCD | Green LED | Red LED | Buzzer |
| --- | --- | --- | --- | --- |
| `VERIFICATION_PENDING` | `display_message` | off | off | optional short prompt |
| `FACE_VERIFIED` and `attendance_created` true | `display_message` | on for a few seconds | off | success beep |
| `ALREADY_MARKED` | `display_message` | off | off | short neutral beep |
| `STUDENT_NOT_FOUND` | `display_message` | off | on for a few seconds | failure beep |
| `STUDENT_NOT_ENROLLED` | `display_message` | off | on for a few seconds | failure beep |
| `SESSION_CLOSED` | `display_message` | off | on for a few seconds | failure beep |
| `FACE_MISMATCH`, `NO_FACE_TEMPLATE`, `NO_FACE_DETECTED`, `MULTIPLE_FACES_DETECTED` | `display_message` | off | on for a few seconds | failure beep |
| `CAMERA_ERROR`, `SESSION_EXPIRED`, `NO_ACTIVE_SESSION`, `CLASSROOM_MISMATCH`, `AMBIGUOUS_SESSION`, `DEVICE_ERROR` | `display_message` | off | on for a few seconds | failure beep |
| `NETWORK_ERROR` (firmware only, no server code) | `Network error` | off | blink | failure beep |

## 6. Retries, expiry, and duplicates

- Default session length is 30 seconds from creation. The school can set 5 to 300 seconds. `expires_at` is absolute UTC.
- If the image arrives after `expires_at`, the code is `SESSION_EXPIRED`. Ask the student to tap the card again and use a new `event_id`.
- If the HTTP call fails or times out, retry the same request with the same `event_id`. Do not mint a new `event_id` until you intend a new attempt.
- One student can have one attendance row per attendance session. A second successful check in that same session returns `ALREADY_MARKED`. Older rows that were stored before sessions existed remain one per student, classroom, and school-local date.
- The node does not mark attendance in its own memory as the source of truth. `attendance_created: true` is the confirmation.

## 7. Serial lines

Two serial shapes exist. Neither one marks attendance.

The line between the Arduino reader and the ESP32 is described in [firmware/README.md](../firmware/README.md), section 8:

- 9600 baud, 8 data bits, no parity, 1 stop bit, newline-terminated.
- Arduino to ESP32: the bare card UID (`A3B2914C`) and `HB` every 3 seconds.
- ESP32 to Arduino: `HB:<wifi><server><camera>`, then `MSG:<text>`, and finally `OK:<text>` or `ERR:<text>`.
- The ESP32 makes the `event_id` itself. A new card presentation gets a new event id. A network retry reuses it.

The optional PC adapter is a different line. It is not the ESP32 protocol above.

- One line: `RFID:A3B2914C`
- The UID is normalized the same way.
- The service then opens the same verification session. The camera step is unchanged.
- This has not been run on the Arduino. Confirm the port, the line format, and level shifting before relying on it. The MFRC522 is 3.3 V. Direct connection of the Uno's 5 V SPI pins is not confirmed safe. See [firmware/README.md](../firmware/README.md).

## 8. Worked example

1. Student taps. Node sends `event_id` `evt-1001` and `card_uid` `A3:B2-91 4C`.
2. Server returns `VERIFICATION_PENDING`, `session_id` 15, `display_message` `Look at camera`, `expires_at` about 30 seconds ahead.
3. Firmware shows `Look at camera` and waits 800 ms.
4. Firmware POSTs the JPEG to `/api/v1/device/sessions/15/image`.
5. Server returns `FACE_VERIFIED`, `status` `completed`, `attendance_created` true.
6. Firmware shows `Attendance OK`, lights the green LED, and sounds the success beep.
7. A network retry of step 4, or a second tap that reuses `evt-1001`, returns the same completed result and does not insert another row.
8. A later tap in the same open session, with a new `event_id`, returns `ALREADY_MARKED` without creating a second row. A tap with no open session returns `NO_ACTIVE_SESSION`.
