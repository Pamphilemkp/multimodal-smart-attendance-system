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

## Link test (do this first if the boards do not talk): `3_Link_Test_Uno` + `4_Link_Test_ESP32`
These two tiny sketches test only the wires between the boards. Upload 3_Link_Test_Uno to the Uno and 4_Link_Test_ESP32 to the ESP32-S3 (the two boards at the same time, each on its own USB cable), then open both Serial Monitors (Uno 9600, ESP32 115200).

| What you see | Meaning |
|---|---|
| Uno: `Uno received: HELLO n` AND ESP32: `ESP32 received: PING n` | The link works in both directions. The problem is in the settings (BENCH_FAKE_ESP32, config.h, server), not the wires. |
| ESP32 receives PING, Uno receives nothing | Direction ESP32 GPIO 2 -> converter -> Uno D2 is broken. |
| Uno receives HELLO, ESP32 receives nothing | Direction Uno D3 -> converter -> ESP32 GPIO 1 is broken. |
| Nothing either way | Check power and grounds, then the converter (below). |
| Strange characters | Common ground missing, or wrong baud (both are 9600). |

Level converter (4-channel, blue board with HV and LV sides), as in your photos:
- HV pin to the Arduino 5 V, LV pin to the ESP32 3.3 V, and GND on both sides joined with the Arduino and the ESP32 GND.
- Channel 1: Arduino D3 to HV1, LV1 to ESP32 GPIO 1 (TX of the Arduino meets RX of the ESP32).
- Channel 2: ESP32 GPIO 2 to LV2, HV2 to Arduino D2 (TX of the ESP32 meets RX of the Arduino).
- Wires must cross: TX goes to RX, never TX to TX.
- Check the labels printed on your ESP32 board: the wires must land on the pins labelled 1 and 2 (they can be printed as IO1/IO2, or RX/TX for GPIO 44/43, which are NOT the same pins).
