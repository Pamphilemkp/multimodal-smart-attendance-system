# Ready-to-open sketches for your parts

Open each folder in the Arduino IDE (File > Open, pick the `.ino`). The `.ino` name equals the folder name, as the IDE requires.

| Step | Folder | Board | What you edit |
|---|---|---|---|
| 1 | `1_i2c_scanner` | Arduino Uno | nothing; read the LCD address in the Serial Monitor (9600) |
| 2 | `2_uno_reader` | Arduino Uno | only `kLcdAddress` if step 1 printed 0x3F |
| 3 | `3_camera_check` | ESP32S3 Dev Module, Partition Huge APP | nothing; Serial Monitor 115200 |
| 4 | `4_s3_controller` | ESP32S3 Dev Module, Partition Huge APP | five lines in `config.h` marked `<== EDIT` |

`camera_pins.h` is the unconfirmed ESP32-S3-EYE style candidate. If step 3 does not print `Sensor found`, send me the exact board name.
Real values in `config.h` must never be committed. The files in this folder are copies of `arduino-rfid/`, `esp32-controller/` and `tools/`; edit the originals and recopy.

For the electronics team's own wiring (Uno SoftwareSerial D2/D3, HC-SR04, 16x2/20x4 LCD, ESP32-S3 GPIO1/2) use `ESP32_RFID_Attendance_System/App_Integrated/` instead. Its ESP32 sketch is a copy of `esp32-controller/controller.ino` with `READER_UID_ONLY 1`.
