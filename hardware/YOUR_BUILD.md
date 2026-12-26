# Your build: exact parts, wiring and steps

Parts (from your photos): Arduino Uno R3, RC522 kit (module, card, key fob), LCD 2004 with PCF8574 I2C backpack,
ESP32-S3-CAM (OV3660, two USB-C ports), 4-channel bidirectional logic level converter (HV1-4 / LV1-4),
buzzer with two wires, breadboard, HC-SR04.

Not used: the HC-SR04. The server has no input for a distance sensor, so it is left out on purpose.
Also needed, not in the photos: one 1k and one 2k resistor (serial divider), one red and one green LED with a
resistor each (330 ohm is ideal; the 1k works too but the LED is dimmer), and jumper wires.

STATUS: all sketches here compile (arduino-cli, no board attached). Nothing has been run on real boards.
Unconfirmed until you test: the camera pin map, GPIO 41 / 42 / 21 / 1 / 2 being exposed on your header, the LCD
address, active or passive buzzer, PSRAM type.

## Wiring (switch everything off and unplug USB while you wire)

Breadboard rails: left "+" = 5 V from the Uno, left "-" = GND. Right "+" = 3.3 V from the Uno, right "-" = GND.
Join the two "-" rails with one wire so all grounds are common.

| From | To | Why |
|---|---|---|
| Uno 5V | left "+" rail | 5 V |
| Uno 3.3V | right "+" rail | 3.3 V |
| Uno GND | left "-" rail | ground |
| Level converter HV | left "+" (5 V) | 5 V side |
| Level converter LV | right "+" (3.3 V) | 3.3 V side |
| Level converter both GND | "-" rail | ground |
| Uno D10 | converter HV1 | RC522 chip select (5 V side) |
| converter LV1 | RC522 SDA | (this pin is SS, not I2C) |
| Uno D13 | converter HV2 | SCK |
| converter LV2 | RC522 SCK | |
| Uno D11 | converter HV3 | MOSI |
| converter LV3 | RC522 MOSI | |
| Uno D9 | converter HV4 | RC522 reset |
| converter LV4 | RC522 RST | |
| RC522 MISO | Uno D12 | 3.3 V signal read directly by the Uno |
| RC522 3.3V | right "+" (3.3 V) | 3.3 V ONLY, never 5 V |
| RC522 GND | "-" rail | |
| RC522 IRQ | nothing | |
| Uno D1 (TX) | 1k resistor, then a node | serial to the camera board |
| the node | 2k resistor to the "-" rail, and ESP32-S3 GPIO41 (RX) | divider: 5 V becomes about 3.3 V |
| ESP32-S3 GPIO42 (TX) | Uno D0 (RX) | 3.3 V signal read directly by the Uno |
| ESP32-S3 GND | "-" rail | common ground |
| ESP32-S3 GPIO1 | resistor, green LED long leg; short leg to "-" rail | green = success |
| ESP32-S3 GPIO2 | resistor, red LED long leg; short leg to "-" rail | red = failure |
| LCD GND | "-" rail | |
| LCD VCC | left "+" (5 V) | the backpack and LCD are 5 V parts |
| LCD SDA | Uno A4 | |
| LCD SCL | Uno A5 | |
| Buzzer red (+) | ESP32-S3 GPIO21 | optional |
| Buzzer black (-) | "-" rail | optional |

The RC522 module's pin row is printed on the board in the order SDA, SCK, MOSI, MISO, IRQ, GND, RST, 3.3V.
Solder the supplied header to it first (the headers in your photo are loose).

Placing the converter on the breadboard: it has two pin rows (HV side and LV side). Push it in so that
the HV row is on one side of the centre trench and the LV row on the other, each pin in its own numbered row.
Then each pin has free holes in the same strip for a jumper wire. If your module's rows are a different
distance apart, move it so the two rows still land on opposite sides of the trench. The row with HV1, HV2,
HV, GND, HV3, HV4 is the 5 V side: connect it to the Uno.

The camera board is powered by its own USB-C cable from your computer or a 5 V / 1 A adapter, not from the Uno.
Use the port that makes upload work with "USB CDC On Boot: Disabled" (the UART port, next to the CH340 chip);
if only the other one works, set "USB CDC On Boot: Enabled".

Unplug the two jumpers on Uno D0 and D1 whenever you upload to the Uno (they share the USB serial pins).

Buzzer test before you connect it: touch red to 3.3 V and black to GND. A continuous tone means ACTIVE:
keep `#define BUZZER_ACTIVE 1`. Only a click means PASSIVE: use `#define BUZZER_ACTIVE 0`.
If the label says more than 20 mA, do not drive it straight from a GPIO.

## Arduino IDE setup

1. File > Preferences > Additional boards manager URLs: `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
2. Tools > Board > Boards Manager: install "esp32 by Espressif Systems" (compiled here with 4.0.0).
3. Sketch > Include Library > Manage Libraries: install `MFRC522` (1.4.12 tested) and `LiquidCrystal I2C` by Frank de Brabander (1.1.2 tested).

The IDE offers to move a sketch into a folder with the same name when you open it: accept.

## Steps, one gate at a time

1. LCD address. Open `tools/i2c_scanner/i2c_scanner.ino`, board Arduino Uno, upload, Serial Monitor 9600.
   Gate: "Found device at 0x27" (or 0x3F). Put that value in `kLcdAddress` in `arduino-rfid/rfid_reader.ino`.
2. Uno + RC522 + LCD. Upload `arduino-rfid/rfid_reader.ino` (board Arduino Uno, D0 and D1 jumpers unplugged).
   Serial Monitor 115200. Gate: the LCD shows "CIU ATTENDANCE / Present your card", and tapping a card prints
   `SCAN e<n>-1 <UID>`. Write down each card's UID: register it on the student exactly as printed.
3. Camera. Open `tools/camera_check/camera_check.ino`, add a tab `camera_pins.h` with the contents of
   `esp32-controller/camera_pins.candidate_esp32s3_eye.h`. Board: your ESP32-S3 (for example "ESP32S3 Dev Module"),
   Partition Scheme: Huge APP, PSRAM: OPI PSRAM for N8R8 / N16R8 modules, QSPI PSRAM for R2 modules
   (read the text on the metal module shield). Serial Monitor 115200.
   Gate: "Camera ... Sensor found, id 0x3660" then "Frame 1: ... JPEG header OK, end OK".
   If it fails, the pin map is wrong for your board: send me the exact board name and I will correct it.
4. Dashboard. Devices > Mode "Physical device" > Create. Use the same device id as in config.h. Copy the key once.
   Open a lesson, with an active student who has a face enrolled and consent recorded, and the card UID from step 2.
5. Controller. Open `esp32-controller/controller.ino`. Tabs: `config.h` (copy of `config.example.h` with your Wi-Fi,
   device id, key, server address, CA certificate, and the S3 block uncommented) and `camera_pins.h`.
   Gate: Serial Monitor shows the Wi-Fi joining, the clock syncing, and the Devices page shows the device Online.
6. Join the Uno and the S3: Uno D1 -> 1k -> node (2k to GND) -> GPIO41, GPIO42 -> Uno D0, and the common ground.
   Gate: tap a card: the LCD status line (third line) goes Reading card, Look at camera, Capturing face,
   Verifying face, then the server's message (for example Attendance OK). The green LED lights for a verified attendance, the red one for a failure.
7. Failure checks: unknown card -> "Unknown card", no attendance row; covered camera -> "Camera error", no row;
   Wi-Fi off -> "Device offline". These must be rejected on the hardware just as the simulator rejects them.

Where the code goes in the Arduino IDE: `rfid_reader.ino` is one tab. `controller.ino` has three tabs: the sketch itself,
`config.h` and `camera_pins.h` (tab menu at the right of the tabs > New Tab). Each extra tab is a file you paste into;
`config.h` and `camera_pins.h` are gitignored because they hold your secrets and your pins.

The hardware has no 3-2-1 countdown and no popup: the camera captures right after "Look at camera".

## Suggested breadboard rows for the level converter

Converter pins in the order printed on the module, HV row on the left of the trench (holes a-e), LV row on the right (holes f-j).
Row 8 to row 13, each pin in its own numbered row:

| Row | Left strip (5 V side) | Right strip (3.3 V side) |
|---|---|---|
| 8 | HV1 <- Uno D10 | LV1 -> RC522 SDA |
| 9 | HV2 <- Uno D13 | LV2 -> RC522 SCK |
| 10 | HV <- 5 V rail | LV <- 3.3 V rail |
| 11 | GND -> GND rail | GND -> GND rail |
| 12 | HV3 <- Uno D11 | LV3 -> RC522 MOSI |
| 13 | HV4 <- Uno D9 | LV4 -> RC522 RST |


## Ready-to-open folders

Everything above is already prepared in `hardware/ready/` (see its README): `1_i2c_scanner`, `2_uno_reader`, `3_camera_check`, `4_s3_controller`. Open a folder with File > Open in the Arduino IDE. In `4_s3_controller/config.h` edit only the five lines marked `<== EDIT` (Wi-Fi name, password, device key, device id, server address). Pins, LEDs, buzzer and the camera pin candidate are pre-set for your parts but still unconfirmed on your board. All four compile (Uno 28%, scanner 11%, camera check 11%, controller 37% with Huge APP). Not run on real boards.

## Connecting your team's working boards to the app

Your team's videos show the Uno + RC522 + LCD reading cards and the ESP32-S3-CAM serving a "Live camera" page. Those are separate sketches with no link to the app. To connect: (1) upload `hardware/ready/2_uno_reader` to the Uno (check the reader wires match SS D10 / RST D9 and the LCD address); (2) copy the working `CAM_PIN_*` defines from the team's camera sketch into `ready/4_s3_controller/camera_pins.h`, edit the five `config.h` lines, upload; (3) add the serial link Uno D1 > 1k > GPIO41 (2k to GND) and GPIO42 > Uno D0, grounds joined; (4) run the API with `--host 0.0.0.0`, allow TCP 8000, check `/api/v1/health` from a phone. Walkthrough video: `docs/team-to-dashboard-guide.mp4`. Not yet seen running on your boards.
