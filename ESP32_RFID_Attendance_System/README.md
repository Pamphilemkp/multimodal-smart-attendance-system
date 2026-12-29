# ESP32-S3 RFID Attendance System

This project uses an Arduino and an ESP32-S3 camera. The Arduino reads an
RC522 RFID card and checks an ultrasonic distance sensor. When someone is
within the detection range, the Arduino sends the card UID to the ESP32. The
ESP32 starts a camera webpage and confirms that a photo frame was captured.

The project contains two separate Arduino sketches. **Do not combine them
into one sketch and do not upload both sketches to the same board.**

## How the project works

1. The HC-SR04 sensor detects an object closer than 80 cm.
2. The Arduino shows `Student Detected` and waits for an RC522 card.
3. The Arduino reads the card UID and sends it to the ESP32 through UART at
   9600 baud.
4. The ESP32 captures one JPEG frame from the OV3660 camera.
5. The ESP32 sends `OK:<UID>` back to the Arduino on success or `ERR:<UID>`
   on failure.
6. The Arduino shows `Photo Captured` and `Success!` or `Camera Error`.

The ESP32 also hosts a live camera webpage on the local network. It does
**not** save attendance records, save images to storage, or upload images to
a database or the internet.

## System overview

| Component | Job |
|---|---|
| Arduino Uno | Reads the RFID card and ultrasonic sensor, controls the LCD/buzzer, and communicates with the ESP32 |
| ESP32-S3 | Connects to Wi-Fi, captures frames, and serves the live camera stream |
| RC522 | Reads the RFID card UID |
| HC-SR04 | Detects when someone is near the reader |
| 16x2 I2C LCD | Displays system status |
| Buzzer | Signals success or failure |
| OV3660 | Provides the live image and captured JPEG frame |

## What you need

### Hardware

- Arduino Uno or compatible Arduino board
- ESP32-S3 board with an OV3660 camera
- RC522 RFID reader and RFID card/tag
- 16 x 2 I2C LCD (address `0x27`)
- HC-SR04 ultrasonic sensor
- Active buzzer
- Breadboard and jumper wires
- USB data cable that supports data and upload for the Arduino
- USB data cable that supports data and upload for the ESP32-S3
- ESP32-S3 board with PSRAM, preferably 8 MB or larger
- 3.3 V-to-5 V compatible level shifter or 5 V-to-3.3 V voltage divider
  for Arduino D3 to ESP32 GPIO 1
- Optional external 5 V power supply for the full circuit

### Software

- [Arduino IDE](https://www.arduino.cc/en/software) 2.x or 1.8.19+
- ESP32 Arduino board package
- Arduino libraries:
  - `MFRC522` by GithubCommunity
  - `LiquidCrystal_I2C` by Frank de Brabander
  - `SoftwareSerial` (included with the Arduino core)
- A USB driver for the ESP32-S3 if it is not detected by Arduino IDE
- A 2.4 GHz Wi-Fi network that permits local HTTP connections

## Project folders

- `ESP32_Camera/ESP32_Camera.ino` - ESP32-S3 camera, Wi-Fi webpage,
  MJPEG stream, and Arduino UART listener.
- `ESP32_Camera/wifi_config.example.h` - Wi-Fi credential template.
- `Arduino_Attendance_Controller/Arduino_Attendance_Controller.ino` -
  Arduino RFID, LCD, ultrasonic, buzzer, and UART controller.

Do not move only the `.ino` file out of its matching folder. Arduino IDE
expects sketch folders to contain the sketch file and any required header
files.

## Get the project files

If the project is in a ZIP file:

1. Extract the ZIP.
2. Keep the `ESP32_Camera` and `Arduino_Attendance_Controller` folders
   together.
3. Open `ESP32_Camera/ESP32_Camera.ino` and
   `Arduino_Attendance_Controller/Arduino_Attendance_Controller.ino`
   separately in Arduino IDE.

If you already downloaded or cloned the project, open these two folders
directly; no build tool, Python script, Node.js setup, or database setup is
required.

## 1. Make the Wi-Fi configuration

In the `ESP32_Camera` folder:

1. Make a copy of `wifi_config.example.h`.
2. Rename the copy to `wifi_config.h`.
3. Open `wifi_config.h`.
4. Replace `YOUR_WIFI_NAME` with the exact Wi-Fi network name.
5. Replace `YOUR_WIFI_PASSWORD` with the Wi-Fi password.
6. Save the file.

Example:

```cpp
const char *wifiName = "MyHomeWiFi";
const char *wifiPassword = "MyPassword123";
```

Use a 2.4 GHz Wi-Fi network. The ESP32 should be able to reach the network
without a captive portal or a device-login page.

## 2. Install Arduino IDE support

### Install the ESP32 board package

1. Open Arduino IDE.
2. Open **File > Preferences**.
3. Add this URL to **Additional Boards Manager URLs**:

   ```text
   https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
   ```

4. Open **Tools > Board > Boards Manager**.
5. Search for `esp32` and install **esp32 by Espressif Systems**.

### Install Arduino libraries

Open **Tools > Manage Libraries** and install:

- `MFRC522` by GithubCommunity
- `LiquidCrystal_I2C` by Frank de Brabander

## 3. Wire the Arduino controller

Connect the components only while the boards are powered off.

### RC522 RFID reader

| RC522 pin | Arduino pin |
|---|---:|
| SDA/SS | D10 |
| SCK | D13 |
| MOSI | D11 |
| MISO | D12 |
| RST | D9 |
| 3.3 V | 3.3 V |
| GND | GND |

Do not power the RC522 module from the Arduino's 5 V pin; use 3.3 V unless
the module has its own marked 5 V-compatible input.

### Ultrasonic sensor

| HC-SR04 pin | Arduino pin |
|---|---:|
| VCC | 5 V |
| TRIG | D6 |
| ECHO | D7 |
| GND | GND |

### LCD I2C module

| LCD I2C pin | Arduino pin |
|---|---:|
| SDA | A4 |
| SCL | A5 |
| VCC | 5 V |
| GND | GND |

### Buzzer

| Buzzer pin | Arduino pin |
|---|---:|
| Signal | D5 |
| Ground | GND |

## 4. Wire the Arduino and ESP32 together

| Signal | Arduino Uno | ESP32-S3 |
|---|---:|---:|
| Arduino TX -> ESP32 RX | D3 | GPIO 1 |
| Arduino RX <- ESP32 TX | D2 | GPIO 2 |
| Common ground | GND | GND |

**Voltage warning:** Arduino Uno TX uses 5 V logic and ESP32-S3 GPIOs use
3.3 V logic. Use a logic-level shifter or voltage divider on Arduino D3 ->
ESP32 GPIO 1. Do not connect Arduino 5 V logic directly to an ESP32 GPIO.

Keep the ground wires connected when both boards are powered.

### Power and ground recommendations

- Connect all component grounds to one common ground.
- Do not connect Arduino 5 V to an ESP32-S3 3.3 V pin.
- Power the ESP32-S3 and OV3660 camera according to the ESP32 board's
  recommended camera-board input. A camera board is often designed for 5 V
  through a board regulator, but the GPIO voltage remains 3.3 V.
- If the Arduino, LCD, and sensors draw too much current from a USB port,
  use a regulated 5 V supply that is rated for the complete circuit and keep
  its ground connected to both boards.
- Disconnect USB or external power before moving or changing wires.

### Exact ESP32-S3 camera and UART pin mapping

| ESP32-S3 signal | GPIO |
|---|---:|
| XCLK | 15 |
| I2C SDA / SCCB SDA | 4 |
| I2C SCL / SCCB SCL | 5 |
| D0 / Y2 | 11 |
| D1 / Y3 | 9 |
| D2 / Y4 | 8 |
| D3 / Y5 | 10 |
| D4 / Y6 | 12 |
| D5 / Y7 | 18 |
| D6 / Y8 | 17 |
| D7 / Y9 | 16 |
| VSYNC | 6 |
| HREF | 7 |
| PCLK | 13 |
| UART RX from Arduino | 1 |
| UART TX to Arduino | 2 |

The sketch uses `PWDN = -1` and `RESET = -1`, so the OV3660 power-down and
reset pins must be tied or managed according to the camera board. Do not
change these GPIO values unless the circuit also uses a different pinout.

## 5. Upload the Arduino sketch

1. Connect the Arduino Uno to the computer with a USB cable.
2. Open `Arduino_Attendance_Controller/Arduino_Attendance_Controller.ino`.
3. In Arduino IDE, select **Tools > Board > Arduino AVR Boards > Arduino Uno**.
4. Select the Arduino port under **Tools > Port**.
5. Click **Verify** to compile the sketch.
6. Click **Upload** to send it to the Arduino.
7. Open **Tools > Serial Monitor** and set the baud rate to `9600`.
8. The LCD should display `Attendance Ready` and then
   `Waiting Student`.
9. If the display remains blank, verify the LCD address and power connections
   before continuing.

## 6. Upload the ESP32 camera sketch

1. Connect the ESP32-S3 to the computer with a USB cable.
2. Open `ESP32_Camera/ESP32_Camera.ino`.
3. Select **Tools > Board > ESP32 Arduino** and choose the ESP32-S3 board
   entry for your module, commonly **ESP32S3 Dev Module**.
4. Use these typical settings:
   - **USB CDC On Boot:** Enabled, if available
   - **Flash Size:** 8 MB or larger, if available
   - **Partition Scheme:** Default 4 MB with spiffs or the largest app
     partition option
   - **PSRAM:** OPI PSRAM or the setting supplied for your ESP32-S3 board
5. Select the ESP32 USB port under **Tools > Port**.
6. Click **Verify**. The ESP32 Arduino core must include the `esp_camera`
   component.
7. Click **Upload**.
8. Open **Tools > Serial Monitor**, set the baud rate to `115200`, and press
   the ESP32 reset button if needed.

If the upload asks for a boot mode, hold **BOOT**, press and release **RST**
or **EN**, then release **BOOT**.

## 7. Run the system

1. Keep the Arduino and ESP32 powered and keep the UART and ground wires
   connected.
2. On the ESP32 Serial Monitor, wait for:
   - `Connecting to WiFi...`
   - `Camera webpage: http://...`
   - A successful camera initialization message, for example
     `Camera initialization: ESP_OK`, may appear only after the first
     camera capture or browser stream request.
3. Copy the printed IP address into a browser on a phone or computer connected
   to the same Wi-Fi network.
4. The camera page should open. Choose a resolution or stop/start the stream.
5. Place your hand or a person less than 80 cm from the ultrasonic sensor.
6. Scan an RFID card or tag.
7. The LCD should show `Card Detected`, then `Photo Captured` and `Success`
   if the ESP32 camera responds.
8. A failed or missing ESP32 response is shown as `Camera Error`. The Arduino
   waits up to 15 seconds for a UART response.

When an RFID card is scanned, the Arduino Serial Monitor at 9600 baud should
print a line similar to `RFID UID: ABCD1234`. The ESP32 Serial Monitor at
115200 baud should print `RFID received: ABCD1234`, then
`Photo captured: <byte count>`, and `Camera response sent to Arduino`.

## What the camera does

The ESP32 does not save photos to an SD card and does not upload photos to a
server. When the Arduino sends an RFID UID, the ESP32 captures a JPEG frame,
returns the frame from memory, and sends `OK:<UID>` back to the Arduino.
The LCD reports success when this confirmation is received.

The live webpage is available at:

```text
http://ESP32-IP-ADDRESS/
```

The camera stream is automatically requested from port `81`.

## Troubleshooting

### Arduino compile error: `MFRC522.h` or `LiquidCrystal_I2C.h` is missing

- Install both library packages from **Tools > Manage Libraries**.
- Close and reopen Arduino IDE after installing libraries.
- Make sure the correct Arduino sketch is open.

### ESP32 compile error: `wifi_config.h` is missing

- Copy `wifi_config.example.h` to `wifi_config.h` inside `ESP32_Camera/`.
- Do not leave the credential file in a different folder.
- Use plain text values and no extra semicolons or quote characters.

### ESP32 compile error: `esp_camera.h` is missing

- Install Espressif's **esp32** board package in Boards Manager.
- Select an ESP32-S3 board entry before uploading.
- Update to a compatible ESP32 Arduino core version if the old core does not
  include the camera component.

### The ESP32 cannot connect to Wi-Fi

- Use 2.4 GHz Wi-Fi.
- Check that the network name and password are exact.
- Restart the ESP32 after changing `wifi_config.h`.
- Make sure the router or network is not blocking new devices.

### The camera does not open

- Confirm the board is ESP32-S3 with PSRAM.
- Select the PSRAM option for the board in Arduino IDE.
- Verify that the OV3660 pins match the ESP32 board's camera connections.
- Check the ESP32 Serial Monitor for `Camera initialization failed`.

### The RFID card is not detected

- Confirm the RC522 is powered with 3.3 V.
- Check SDA, SCK, MOSI, MISO, RST, and GND connections.
- Confirm the library `MFRC522` is installed.

### LCD text is missing

- Check SDA/A4, SCL/A5, VCC, and GND.
- The code expects address `0x27`. If your module uses another address, run
  an I2C address scanner and update `LiquidCrystal_I2C lcd(...)` accordingly.

### Arduino and ESP32 do not communicate

- Keep a common ground connection.
- Use level shifting or a voltage divider from Arduino D3 to ESP32 GPIO 1.
- Check Arduino D3 is TX and D2 is RX.
- Open both Serial Monitors; they are both set to 9600 baud through the UART
  sketch, while the ESP32 USB monitor uses 115200 baud.
- A USB cable connected to one board also may require the Serial Monitor to
  be closed before uploading to the other board.

## Connecting this project to the attendance application

The sketches above are the team's bench tests: they never contact the attendance server. For the version that talks to the dashboard, with the same wiring and pins, use the `firmware/` folder at the root of this repository and read `firmware/README.md`.
