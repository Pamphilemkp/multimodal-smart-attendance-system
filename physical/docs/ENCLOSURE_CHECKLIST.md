# Boxed unit: check list (Arduino Uno + ESP32-S3-CAM + RC522 + HC-SR04 + LCD 20x4 + buzzer + green/red LEDs)

The picture of the box shows the same parts this app is written for. Nothing here has been run on the boxed unit yet.

## What already matches the code
| Part in the box | In the code |
|---|---|
| RC522 reader | Arduino pins D10 (SS), D9 (RST), D11/D12/D13 (SPI), 3.3 V |
| HC-SR04 | D6 (TRIG), D7 (ECHO), 5 V; cards are read only when someone is closer than 80 cm |
| LCD 20x4 (I2C) | A4/A5, address 0x27 (try 0x3F if blank), `LCD_COLS 20`, `LCD_ROWS 4` |
| Buzzer | D5 |
| ESP32-S3-CAM | GPIO 1 (RX) and GPIO 2 (TX) to Arduino D3/D2, camera pins in `camera_pins.h` |

## The one thing to confirm: the LEDs
The Arduino sketch can light the green LED on success and the red LED on failure, but the pins are **to be confirmed**
with the electronics team (they are off by default). Ask them which Arduino pins the LEDs are on, each with its resistor.
Free pins in this wiring are D4 and D8. Then edit these two lines at the top of `physical/uno_reader/uno_reader.ino`:

    #define LED_GREEN_PIN 4   // example: the pin the team used
    #define LED_RED_PIN 8

If the LEDs are wired to the ESP32 instead, tell me the GPIO numbers: that needs a change in the ESP32 program.

## After the box is powered: connect it to the dashboard
1. Laptop: start the backend with `--host 0.0.0.0 --port 8000` and the frontend with `npm run dev`; note the laptop IPv4 (`ipconfig`); allow port 8000 in the firewall.
2. Dashboard > Devices: create a device, mode Physical device; copy the key (shown once).
3. In `config.h` of the ESP32 folder you chose (`physical/esp32_arduino_ide` or `physical/esp32_platformio/include`; copy it from `config.example.h`), edit the five EDIT lines (Wi-Fi 2.4 GHz, key, device id, `http://<laptop-ip>:8000`; for the bench test remove `//` before `ALLOW_INSECURE_HTTP 1`). Upload with PlatformIO (environment `app`).
4. Arduino: upload `uno_reader` with `BENCH_FAKE_ESP32 1`, tap each card and write down the UID shown on the LCD.
5. Dashboard > Students > the student > RFID card > Card UID > Assign card. The student also needs an enrolled face, consent and an open lesson.
6. Arduino: set `BENCH_FAKE_ESP32 0`, upload again, close the box lid only after the first test works.
7. Tap the card and look at the camera. Expected: LCD steps, "Attendance OK", two beeps, green LED; then a row on the Attendance page.

Tip: keep the back cover removable until the first full test works, because the USB ports of both boards are needed for uploading.
