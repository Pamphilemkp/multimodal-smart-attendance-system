# Hardware integration

The electronics team owns wiring, firmware, the LCD, LEDs, the buzzer, RFID scanning, and ESP32 communication. The software owns records, RFID lookup, face enrollment and verification, attendance, the database, the API, reports, and the dashboard.

Physical integration is not complete. Nothing in this repository toggles a pin or claims that a board has been read end to end. The scanner and the development simulator share the attendance service. The camera capture step stays separate from recognition.

Two camera paths exist in software. The verified path is an image upload: the node, or the development webcam, POSTs a JPEG or PNG to `/api/v1/device/sessions/{session_id}/image` or the staff equivalent. The other path is a per-device `camera_capture_url` that the server GETs. That URL is unconfirmed until the firmware is tested. Do not assume an ESP32-CAM exposes `/capture`.

The server returns result codes. Firmware maps them to the LCD, LEDs, and buzzer, including a local `NETWORK_ERROR` state when the board cannot reach the server. That state is not a server code. The mapping is in [device-communication-protocol.md](device-communication-protocol.md). It has not been tried on hardware. Firmware must not mark attendance by itself.

## Parts

- Arduino Uno
- MFRC522 (RC522) and RFID cards
- ESP32-WROOM-32D
- ESP32-CAM, AI-Thinker camera model
- Character LCD, not an OLED
- Buzzer, red LED, green LED
- Power and Wi-Fi

## RC522 to the Uno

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

The MFRC522 is a 3.3 V part. The Uno's SPI pins are 5 V logic. Those signal pins may not be 5 V-safe. Level shifting has to be verified on the bench before the reader is treated as reliable. This software does not perform that check.

If the Uno forwards UIDs over USB serial, the line format is `RFID:<uid>` at 115200 baud, newline-terminated. The Python serial adapter implements that format and reconnects when the port drops. It has been tested with a fake port only.

## ESP32-CAM and the WROOM

These connections are a proposal. They are not proven, and the WROOM's final role and pins are unconfirmed.

| Proposed link | Notes |
| --- | --- |
| CAM U0T / TX to WROOM RX | UART |
| CAM U0R / RX to WROOM TX | UART |
| Common GND | required |
| 5 V supply | only if the board's own specification allows it |
| GPIO0 | ground it only to enter download mode |

The ESP32-CAM sketch was compiled as CameraWebServer on core 2.0.11. Upload then failed with a boot-mode error. That is a hardware/boot problem. The Python application is not changed to paper over it.

Do not assume the camera serves `/capture`. Each device row has its own `camera_capture_url`. Until the firmware is flashed and a browser or `curl` can fetch a JPEG from that URL, leave the field empty or point it at a URL you have actually opened. An empty URL becomes `CAMERA_ERROR` / `Camera not configured` when the server is asked to capture.

## What the server will do once a URL works

`POST /api/v1/device/sessions/{id}/capture` waits the configured delay (default 800 ms) and then GETs the device URL with the configured timeout (default 8 seconds). It checks the HTTP status, the size limit, and that the body decodes as JPEG or PNG. The bytes are not stored.

The node can instead take the picture itself and POST it as multipart field `image`. That path has the same checks.

## Firmware behavior

The firmware displays `display_message` and drives the LEDs and buzzer from `result_code`. The mapping is in [device-communication-protocol.md](device-communication-protocol.md). Python returns those fields and does not write LCD or GPIO code.

## Checklist that cannot be executed yet

These items need the boards, a bench supply, and a person who can see the LCD. They were not run for this repository.

1. Confirm 3.3 V power on the RC522 and measure whether SCK, MOSI, MISO, SS, and RST need level shifters against the Uno.
2. Read a known card on the Uno and confirm the serial line is exactly `RFID:` plus the UID plus a newline, at 115200 baud.
3. Resolve the ESP32-CAM boot-mode upload failure. GPIO0 is grounded only while downloading. Confirm the board then boots the camera sketch without it held low.
4. Fetch one JPEG from the camera with the URL the firmware really serves. Put that exact URL on the device row.
5. Confirm or discard the proposed CAM-to-WROOM UART wiring, including the supply voltage against the board datasheet.
6. Enroll a consenting volunteer from a real photo, then run genuine and non-match attempts under the room's lighting. Record scores with `python -m app.scripts.calibrate_threshold`. Do not treat 0.363 as a measured error rate.
7. Walk one card through scan, LCD `Look at camera`, image submit, green LED, and a single attendance row.
8. Walk an unknown card, a mismatch, a covered camera, two faces, a late image, and a second tap the same day. Confirm each failure leaves the attendance table unchanged, and that the second success returns `ALREADY_MARKED`.
9. Drop the Wi-Fi link mid-session and confirm the firmware retries the same `event_id` rather than inventing a local attendance mark.
10. Confirm `last_seen_at` moves only after a successful authenticated call, and that a silent node shows "Not recently seen" on the dashboard.

## Offline queue

A node that loses Wi-Fi has no queue in this version. When one is added, it should store the original `event_id` and replay the scan request. The server already returns the original result for that id, so a replay cannot double-mark.
