# Arduino + ESP32 do not work together: find the broken link

Open TWO Serial Monitors if you can (two Arduino IDE windows): the Uno at 9600, the ESP32 at 115200. Tap a registered card and compare with the table.

First, the two settings that most often explain "each board works alone":
1. Uno sketch: `#define BENCH_FAKE_ESP32 0` (with 1 the Uno never talks to the ESP32). Upload the Uno again after changing it.
2. ESP32 `config.h`: `SERVER_BASE` is `http://<laptop-ip>:8000` and the line `#define ALLOW_INSECURE_HTTP 1` has no `//` in front. The server must run with `--host 0.0.0.0`, firewall open for port 8000.

| Uno Serial Monitor (9600) | ESP32 Serial Monitor (115200) | Meaning and fix |
|---|---|---|
| no `Sent to ESP32:` line | - | Uno is still in bench mode (BENCH_FAKE_ESP32 1) or the card was not read. |
| `Sent to ESP32: 04A1B2C3`, then `No answer: ESP32?` | no `From Arduino:` line | The wire does not reach the ESP32: Uno D3 > 1k > GPIO 1 (2k to GND at that point), common GND. Check the 1k/2k values and that GPIO 1 is the pin used. Swap nothing else yet. |
| same | `From Arduino:` shows strange characters | Baud/level problem: both must be 9600 (READER_BAUD 9600), grounds joined. |
| same | `Device offline` repeating | The ESP32 is not on Wi-Fi: SSID/password, 2.4 GHz only. |
| `From ESP32: Server unreachable` | `Server answer to the card scan: HTTP -1` (or 0) | ESP32 cannot reach the laptop: IP address in `SERVER_BASE`, same Wi-Fi, firewall, `--host 0.0.0.0`, `ALLOW_INSECURE_HTTP 1`. Test `http://<ip>:8000/api/v1/health` from a phone. |
| `ERR: Device error` | `HTTP 401` | Wrong DEVICE_API_KEY or DEVICE_ID: copy the key again (Regenerate key on the Devices page). |
| `ERR: Unknown card` | `HTTP 200` | The server does not know this UID: assign it to a student. |
| `ERR: Not enrolled` / `No open session` | `HTTP 200` | Student not in the class, or no open lesson for the device's class. |
| `ESP32: Look at camera` then `Camera error` | `Camera init failed` at boot | Camera pins/PSRAM: see camera_pins.h and the Tools > PSRAM setting that worked in the team's camera sketch. |
| `ESP32: Look at camera` then OK/ERR | photo taken | Working. |

"Opens the camera" means: after the card is accepted, the ESP32 prints `Look at camera` and takes the photo about a second later. There is no live video in this mode.

Send me both Serial Monitor outputs for one tap (never the Wi-Fi password or the device key) and I can say exactly which row applies.
