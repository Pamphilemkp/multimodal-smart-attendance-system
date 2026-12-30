# First-day guide: from "boards plugged in" to "the dashboard shows the attendance"

Written for someone who knows the dashboard but not electronics. Windows is assumed. Technical detail lives in `README.md`.

## 1. How the pieces talk (in plain words)

```
 card ──► RC522 reader ──► ARDUINO ──(2 wires)──► ESP32 camera board ──(Wi-Fi)──► YOUR LAPTOP (server) ──► DASHBOARD
          reads the card    shows messages          takes the photo                 decides: who is this,
          number (UID)      on the LCD, beeps       and talks to the server         is the face the same?
```

- **The card UID** is a number stored in every card (like `04A1B2C3`). The reader reads it. It is unique per card.
- **The Arduino** is the "front desk": it reads the card, shows messages on the screen, beeps.
- **The ESP32** is the "messenger with eyes": it has Wi-Fi and the camera. It sends the UID to your server, takes the photo when the server asks, sends the photo, and passes the server's answer back to the Arduino.
- **Your server decides.** If the card belongs to a student and the face matches, it saves one attendance row. The boards never decide attendance themselves.
- The server only listens to a **registered device with its secret key**. That is why you create the device in the dashboard first.

## 2. Before the boards arrive: prepare the dashboard (30 min)

1. Run the backend and the frontend as usual (see the main `README.md`). For the boards, start the backend like this so the ESP32 can reach it:
   ```
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. Make sure you have: a class with students, a course, and a **lesson that is open now** (the system refuses taps when no lesson is open: `No open session`).
3. Each student that must be checked needs: an **active profile**, an **enrolled face** (Students > the student > face enrolment), and **recorded consent**. Otherwise the answer is `Not enrolled` or `No enrolled face`.
4. **Devices > Create device**: mode **Physical device**, an id such as `classroom-node-01`, assigned to the room/class of the lesson. **Copy the key it shows: it is shown only once.** Keep it in a note: it goes into `config.h` later.

## 3. How to register a card (UID) for a student

You need the card's UID. There are three ways to read it. Use the first.

1. **With the Arduino sketch from this folder (easiest).** Tap the card on the reader. After the server's answer (even `Unknown card`), the LCD shows **`Card UID:`** and the number for 4 seconds, for example `04A1B2C3`. The Serial Monitor (9600) prints `Card UID to register: 04A1B2C3` as well.
2. With the team's original sketch: the Serial Monitor prints `RFID UID: ...` (9600 baud).
3. Photograph the screen and read it carefully: letters are `A-F`, digits `0-9`. `0` and `O` are different: it is always zero.

Then in the dashboard:

1. **Students** > open the student > panel **RFID card** > type the UID in **Card UID** > **Assign card**.
   (Or fill **RFID card UID** when you create the student.)
2. Any format works: `04A1B2C3`, `04:a1:b2:c3` and `04-A1-B2-C3` are the same card. The server stores it in capital letters without separators.
3. A card can belong to only one active student. To give a student a new card, tick **Replace the current active card**.
4. Check: tap the card again. The LCD must now say `Look at camera` instead of `Unknown card`. The page **RFID cards** lists the card with its student and keeps a history.

One card = one student. If two students share a card you will get `Card UID is already assigned`.

## 4. When the electronics team has everything connected

Do the steps in this order. Each step has "what you should see". **If a step does not match, stop and send me the screenshot/Serial Monitor text; do not continue.**

### 4.1 Install on your laptop (once)
1. **Arduino IDE 2.x** for the Uno: **Tools > Manage Libraries**, install `MFRC522` (GithubCommunity) and `LiquidCrystal I2C` (Frank de Brabander). 2. **Visual Studio Code + the PlatformIO IDE extension** for the ESP32 (full steps in `physical/README.md`, section 1).

### 4.2 The Arduino, alone (the ESP32 may stay unplugged)
1. Plug the **Arduino** into the laptop with its USB cable. **Tools > Board: Arduino Uno. Tools > Port:** the new `COMx` (unplug and replug to see which one appears).
2. Open `uno_reader/uno_reader.ino`. Change `#define BENCH_FAKE_ESP32 0` to **`1`**. If the screen is 16x2 set `LCD_COLS 16`, `LCD_ROWS 2`. Click **Upload** (the arrow).
3. See: the screen shows `Attendance Ready` and `Waiting Student`. Bring a hand close to the distance sensor (under 80 cm): `Student Detected / Scan Your Card`. Tap a card: `Card Detected`, `Look at camera`, `Capturing face`, `Verifying face`, then a fake answer (alternating `Attendance OK` with two beeps, and `Unknown card` with a low beep), then `Card UID:` and the number.
4. **Register your cards now** (section 3). Come back here when all test cards are registered.
- Blank screen: change `LCD_ADDRESS` to `0x3F`. `RC522 NOT FOUND`: reader wires or its 3.3 V. Stuck on `Waiting Student`: the distance sensor (or set `USE_DISTANCE_GATE 0`).

### 4.3 The camera, alone
Plug the ESP32 with **its own** USB cable. You can skip this stage: the attendance program starts the camera itself and the dashboard reports `Camera started`. (If you want to see a live picture first, the team's `ESP32_RFID_Attendance_System/ESP32_Camera` sketch shows one; upload the attendance program again afterwards.)

### 4.4 The server reachable from the board
1. On the laptop, `ipconfig`: note the **IPv4 address** (for example `192.168.0.20`). The laptop and the ESP32 must be on the **same Wi-Fi** (2.4 GHz).
2. Allow the backend through Windows Firewall: port **8000**, **Private** network.
3. From a phone on the same Wi-Fi open `http://192.168.0.20:8000/api/v1/health` (your address). You must get an answer. If not: firewall or different Wi-Fi.

### 4.5 The ESP32 with the attendance code
1. Open `physical/esp32_platformio` in VS Code (PlatformIO) or `physical/esp32_arduino_ide` in Arduino IDE (see `physical/README.md` section 3). Copy `config.example.h` to `config.h` in the same folder and edit the 5 lines marked `<== EDIT`: Wi-Fi name, Wi-Fi password, the **device key** from step 2.4, the device id (same as in the dashboard), and `SERVER_BASE "http://192.168.0.20:8000"` (no `/` at the end). For this first test remove the `//` before `#define ALLOW_INSECURE_HTTP 1`.
2. Bottom bar: environment **`app`**, then **Upload** (the arrow). (If it will not start uploading: hold **BOOT**, press **RST**, release **BOOT**.)
3. See: the Serial Monitor (plug icon, 115200) prints the settings block, then `Status | wifi=OK server=OK ...` lines. In the dashboard **Devices**, the device turns **Online** within a minute. `401` or `Device error` = wrong key or device id.

### 4.6 Both boards together
1. Arduino sketch: set `BENCH_FAKE_ESP32` back to **`0`**, upload again.
2. Check the three wires between the boards: Arduino D3 → level converter → ESP32 GPIO 1, ESP32 GPIO 2 → Arduino D2, and the grounds. Both boards powered.
3. Hand near the sensor, tap a **registered** card, look at the camera.
4. See on the LCD in order: `Contacting server` > `Reading card` > `Look at camera` > `Capturing face` > `Verifying face` > the server's answer (`Attendance OK`, two beeps).
5. See on the dashboard: **Attendance** has one new row (method RFID + face). Rejected taps create no row: they appear on **System diagnostics**.

### 4.7 Tests you must do before trusting it
Unregistered card (`Unknown card`) · registered card, camera covered (rejected) · registered card, a different person's face (`Face mismatch`) · the same card twice (`Already marked`) · no open lesson (`No open session`) · Wi-Fi off (`Server unreachable` after a few seconds).

## 5. Common problems

| You see | Likely cause | What to do |
|---|---|---|
| `No answer: ESP32?` on the LCD | the two boards are not talking | wires D3/GPIO1, GPIO2/D2, common ground; ESP32 running the **attendance** program, and the wire test in `physical/README.md` section 5 |
| `Server unreachable` | ESP32 cannot reach the laptop | step 4.4; address in `config.h`; backend started with `--host 0.0.0.0` |
| `Device error` | wrong device key/id | create the device again or copy the key again; same id in dashboard and `config.h` |
| `Unknown card` | UID not registered | section 3 |
| `Not enrolled` / `No enrolled face` | student missing face enrolment or consent | dashboard, student page |
| `No open session` | no lesson open now for this room | open the lesson, check the device's room |
| `Camera error` | camera did not give a picture | pins, PlatformIO environment (PSRAM), 5 V power |
| Random restarts | weak USB power | other cable/port or a proper 5 V supply |

## 6. What to send me if something fails

A photo of the LCD, the Arduino Serial Monitor text (9600 baud), the ESP32 Serial Monitor text (115200 baud), and the **Diagnostics** page. Do not send the Wi-Fi password or the device key.

## Not verified

This code compiles; it has not been run on your boards yet. Everything above that says "you should see" is what the code is written to do.
