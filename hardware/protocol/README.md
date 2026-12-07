# Serial line and feedback

The Arduino reads the card. The ESP32 controller talks to the server. Neither board decides that a student is present.

## Arduino to controller

115200 baud, 8 data bits, no parity, 1 stop bit, one newline-terminated line.

```text
SCAN e17-4 A3B2914C
```

| Field | Rule |
| --- | --- |
| `SCAN` | Fixed word. A line with any other first word is ignored. |
| `event_id` | Chosen by the reader for this card presentation. Letters, digits, dash, underscore. No spaces. Reused on a resend. A new presentation after the card leaves gets a new id. |
| `UID` | Hex uppercase, no spaces, colons, or dashes. |

While that card is still in the field, the reader does not allocate another event id. If the controller has not answered, the reader repeats the same line. The controller answers when it has accepted the line for HTTP retry, not when attendance is saved:

```text
ACK e17-4
```

The optional PC serial adapter is a different line, `RFID:<uid>`, and it is not this controller protocol. It also does not decide attendance.

## Controller to server

`POST /api/v1/device/rfid/scans` with header `X-Device-Key` and JSON `device_id`, `event_id`, `card_uid`. Do not send a clock time. If the socket fails, retry that same `event_id`.

`GET /api/v1/device/sessions/{session_id}` with the same key. Stop when `state` is `completed`. `image_required` is true only while a picture is still required.

## Controller to camera (UART1)

```text
controller -> camera:  SNAP\n
camera -> controller:  JPEG <byte_count>\n<raw bytes>\nEND\n
camera -> controller:  CAMERA_ERROR\n
```

The controller rejects the frame unless it starts `FF D8`, ends `FF D9`, has exactly `byte_count` bytes, and is at most 60000 bytes. It then uploads it with `POST /api/v1/device/sessions/{session_id}/image`, multipart field `image`, file name `frame.jpg` (the server requires a `.jpg`, `.jpeg` or `.png` name). Up to 3 attempts with the same frame; the server returns the stored result for a session that already completed. Do not assume the ESP32-CAM serves `/capture`.

## Heartbeat

`POST /api/v1/device/heartbeat`, body `{}`, header `X-Device-Key`, every 30 s while idle.

Status: the backend side is tested over real HTTP. The sketches are not compiled or run on boards.

## Result to lamps and buzzer

Show `display_message` on the character LCD. Branch the lamps and the buzzer on the code and on `attendance_created`. A card read is not success.

| Condition | Green | Red | Buzzer |
| --- | --- | --- | --- |
| `VERIFICATION_PENDING`, or `image_required` true | off | off | short waiting beep |
| `FACE_VERIFIED` and `attendance_created` true | on for a few seconds | off | success beep |
| `ALREADY_MARKED` | off | off | short neutral beep |
| Any other completed server code | off | on for a few seconds | failure beep |
| `NETWORK_ERROR` (local only, the board cannot reach the server) | off | blink | failure beep |

`FACE_VERIFIED` with `attendance_created` false is not success. Use the failure beep and the red lamp.


## Transport security

Production calls use `https://` with certificate-chain and host-name validation (CA pinned in `config.h`). The sketch refuses plain http unless `ALLOW_INSECURE_HTTP` is compiled in for bench work, and a failed TLS handshake is reported locally as `NETWORK_ERROR`. See `../README.md` ("HTTPS between the controller and the server").
