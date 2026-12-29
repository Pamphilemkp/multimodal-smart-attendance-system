/*
  Arduino Uno side of the attendance system, for the wiring of ESP32_RFID_Attendance_System.

  Same wiring as the team's Arduino_Attendance_Controller:
    RC522   SDA D10, SCK D13, MOSI D11, MISO D12, RST D9, 3.3 V, GND
    HC-SR04 TRIG D6, ECHO D7, 5 V, GND
    LCD I2C SDA A4, SCL A5, 5 V, GND
    Buzzer  D5 (signal), GND
    ESP32   Arduino D3 (TX) -> 1k -> GPIO 1 (2k from that point to GND), Arduino D2 (RX) <- GPIO 2, common GND

  What is new: the ESP32 now talks to the attendance server. Over the same 9600 baud link:
    Arduino -> ESP32   <UID>\n                  the card UID, uppercase hex, e.g. 04A1B2C3
    ESP32 -> Arduino   MSG:<text>\n             progress shown on the LCD (Look at camera, Capturing face, ...)
    ESP32 -> Arduino   OK:<text>\n              attendance accepted (or already marked)
    ESP32 -> Arduino   ERR:<text>\n             rejected, or a device or network problem
  The server decides. This sketch never decides attendance by itself.

  To REGISTER a card: tap it. After the server's answer the LCD shows "Card UID:" and the UID for 4 seconds
  (also in the Serial Monitor). Type that UID on the student's page in the dashboard (RFID card > Assign card).

  Bench test WITHOUT the ESP32 or the server: set BENCH_FAKE_ESP32 to 1 below. Every card tap then
  plays a made-up answer, alternately OK and ERR. It proves the reader, the LCD, the sensor and the
  buzzer only. Set it back to 0 for real use.

  Libraries: MFRC522 (GithubCommunity), LiquidCrystal I2C (Frank de Brabander).
  Board: Arduino Uno. Unplug nothing: this sketch uses SoftwareSerial on D2/D3, not the USB pins.
*/
#include <SPI.h>
#include <MFRC522.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <SoftwareSerial.h>

// ---- Settings you may change ----------------------------------------------------------------
#define BENCH_FAKE_ESP32 0        // 1 = test without the ESP32 (fake answers)
#define LCD_ADDRESS 0x27          // 0x3F on some modules: run an I2C scanner if the screen stays blank
#define LCD_COLS 20               // 16 for a 16x2 LCD, 20 for a 20x4 LCD
#define LCD_ROWS 4                // 2 or 4
#define USE_DISTANCE_GATE 1       // 1 = only read cards when someone is closer than NEAR_CM (as the team's sketch)
#define NEAR_CM 80
#define LED_GREEN_PIN -1          // TO BE CONFIRMED with the electronics team: Arduino pin of the green LED (-1 = no LED)
#define LED_RED_PIN -1            // TO BE CONFIRMED: Arduino pin of the red LED (-1 = no LED). D4 and D8 are free in this wiring.
#define SHOW_UID_AFTER_TAP 1      // 1 = after every tap, show the card UID for 4 s (use it to register cards in the dashboard)
const unsigned long kReplyTimeoutMs = 60000;  // the server needs a few seconds: scan, photo, face match

// ---- Pins (same as the team's sketch) -------------------------------------------------------
#define RFID_SS 10
#define RFID_RST 9
#define TRIG_PIN 6
#define ECHO_PIN 7
#define BUZZER 5

SoftwareSerial esp(2, 3);  // RX = D2 (from ESP32 GPIO 2), TX = D3 (to ESP32 GPIO 1 through the divider)
MFRC522 rfid(RFID_SS, RFID_RST);
LiquidCrystal_I2C lcd(LCD_ADDRESS, LCD_COLS, LCD_ROWS);

unsigned long lastScan = 0;
const unsigned long kScanDelayMs = 3000;
char rxLine[48];
byte rxUsed = 0;

bool statusForce = true;       // redraw the two status rows after the LCD was cleared
char statusRow[2][21];
unsigned long lastHbSent = 0;
unsigned long lastHbReply = 0;
char espFlags[4] = {'-', '-', '-', 0};   // from the ESP32: Wi-Fi, server, camera (1 ok, 0 failed, - unknown)
const unsigned long kHbEveryMs = 3000;
const unsigned long kLinkLostMs = 10000;

void clearLcd() {
  lcd.clear();
  statusForce = true;
}

void lcdLine(byte row, const char *text) {
  if (row >= LCD_ROWS) return;
  lcd.setCursor(0, row);
  byte i = 0;
  for (; i < LCD_COLS && text[i] != '\0'; i++) lcd.print(text[i]);
  for (; i < LCD_COLS; i++) lcd.print(' ');
}

float getDistance() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  unsigned long duration = pulseIn(ECHO_PIN, HIGH, 30000);
  if (duration == 0) return 999;
  return duration * 0.0343 / 2;
}

void readUid(char *out, size_t outLen) {
  size_t used = 0;
  out[0] = '\0';
  for (byte i = 0; i < rfid.uid.size && used + 2 < outLen; i++) {
    snprintf(out + used, outLen - used, "%02X", rfid.uid.uidByte[i]);
    used += 2;
  }
}

// Collects characters from the ESP32 until a full line is there. Never blocks.
bool readEspLine(char *out, size_t outLen) {
  while (esp.available()) {
    char c = (char)esp.read();
    if (c == '\r') continue;
    if (c == '\n') {
      rxLine[rxUsed] = '\0';
      rxUsed = 0;
      strncpy(out, rxLine, outLen - 1);
      out[outLen - 1] = '\0';
      return out[0] != '\0';
    }
    if (rxUsed < sizeof(rxLine) - 1) rxLine[rxUsed++] = c;
  }
  return false;
}

void ledsOff() {
  if (LED_GREEN_PIN >= 0) digitalWrite(LED_GREEN_PIN, LOW);
  if (LED_RED_PIN >= 0) digitalWrite(LED_RED_PIN, LOW);
}
void ledResult(bool ok) {
  ledsOff();
  int p = ok ? LED_GREEN_PIN : LED_RED_PIN;
  if (p >= 0) digitalWrite(p, HIGH);
}
void soundOk()   { tone(BUZZER, 1500, 120); delay(180); tone(BUZZER, 2000, 160); }
void soundFail() { tone(BUZZER, 500, 500); }

const char *flagText(char f) { return f == '1' ? "OK" : (f == '0' ? "NO" : "--"); }

// Every 3 s ask the ESP32 "HB"; it answers "HB:<wifi><server><camera>". This proves the two wires work in both
// directions and tells us what the ESP32 sees. Shown on LCD rows 3 and 4 and in the Serial Monitor.
void pumpEspStatus() {
#if !BENCH_FAKE_ESP32
  if (millis() - lastHbSent >= kHbEveryMs) {
    lastHbSent = millis();
    esp.println(F("HB"));
  }
  char line[48];
  while (readEspLine(line, sizeof(line))) {
    if (strncmp(line, "HB:", 3) == 0 && strlen(line) >= 6) {
      lastHbReply = millis();
      espFlags[0] = line[3];
      espFlags[1] = line[4];
      espFlags[2] = line[5];
    }
  }
#endif
}

void drawStatusRows() {
  if (LCD_ROWS < 4) return;
  char r2[21], r3[21];
#if BENCH_FAKE_ESP32
  snprintf(r2, sizeof(r2), "BENCH MODE");
  snprintf(r3, sizeof(r3), "no ESP32 needed");
#else
  bool link = lastHbReply != 0 && millis() - lastHbReply < kLinkLostMs;
  if (link) {
    snprintf(r2, sizeof(r2), "ESP32:OK WiFi:%s", flagText(espFlags[0]));
    snprintf(r3, sizeof(r3), "Server:%s Camera:%s", flagText(espFlags[1]), flagText(espFlags[2]));
  } else {
    snprintf(r2, sizeof(r2), "ESP32:NO  WiFi:--");
    snprintf(r3, sizeof(r3), "Server:-- Camera:--");
  }
#endif
  if (statusForce || strcmp(r2, statusRow[0]) != 0 || strcmp(r3, statusRow[1]) != 0) {
    if (strcmp(r2, statusRow[0]) != 0 || strcmp(r3, statusRow[1]) != 0) {
      Serial.print(F("Status: "));
      Serial.print(r2);
      Serial.print(F(" | "));
      Serial.println(r3);
    }
    strcpy(statusRow[0], r2);
    strcpy(statusRow[1], r3);
    lcdLine(2, r2);
    lcdLine(3, r3);
    statusForce = false;
  }
}

void setup() {
  Serial.begin(9600);
  esp.begin(9600);
  SPI.begin();
  rfid.PCD_Init();
  lcd.init();
  lcd.backlight();
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(BUZZER, OUTPUT);
  digitalWrite(BUZZER, LOW);
  if (LED_GREEN_PIN >= 0) pinMode(LED_GREEN_PIN, OUTPUT);
  if (LED_RED_PIN >= 0) pinMode(LED_RED_PIN, OUTPUT);
  ledsOff();

  lcdLine(0, "Attendance Ready");
  byte version = rfid.PCD_ReadRegister(MFRC522::VersionReg);
  if (version == 0x00 || version == 0xFF) {
    lcdLine(1, "RC522 NOT FOUND");  // wiring problem: SDA/SCK/MOSI/MISO/RST or its 3.3 V
    Serial.println(F("RC522 not found: check its wires and 3.3 V"));
    delay(3000);
  } else {
    lcdLine(1, BENCH_FAKE_ESP32 ? "BENCH: fake server" : "Waiting Student");
    Serial.print(F("RC522 version 0x"));
    Serial.println(version, HEX);
    delay(1500);
  }
  clearLcd();
}

void loop() {
  pumpEspStatus();
  drawStatusRows();
#if USE_DISTANCE_GATE
  if (getDistance() > NEAR_CM) {
    lcdLine(0, "Attendance Ready");
    lcdLine(1, "Waiting Student");
    return;
  }
  lcdLine(0, "Student Detected");
#else
  lcdLine(0, "Attendance Ready");
#endif
  lcdLine(1, "Scan Your Card");

  if (millis() - lastScan < kScanDelayMs) return;
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  char uid[24];
  readUid(uid, sizeof(uid));
  Serial.print(F("RFID UID: "));
  Serial.println(uid);

  clearLcd();
  lcdLine(0, "Card Detected");
  lcdLine(1, "Contacting server");
  if (LCD_ROWS >= 4) {
    char row2[24];
    snprintf(row2, sizeof(row2), "UID %s", uid);
    lcdLine(2, row2);   // handy when you register the card on the student in the dashboard
  }

  runPresentation(uid);

#if SHOW_UID_AFTER_TAP
  clearLcd();
  lcdLine(0, "Card UID:");
  lcdLine(1, uid);
  Serial.print(F("Card UID to register: "));
  Serial.println(uid);
  delay(4000);
#endif

  ledsOff();
  lastScan = millis();
  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
  delay(1500);
  clearLcd();
}

void showResult(bool ok, const char *text) {
  lcdLine(0, ok ? "Attendance" : "Not accepted");
  lcdLine(1, text);
  ledResult(ok);
  if (ok) soundOk(); else soundFail();
  Serial.print(ok ? F("OK: ") : F("ERR: "));
  Serial.println(text);
}

#if BENCH_FAKE_ESP32
void runPresentation(const char *uid) {
  static bool nextOk = true;
  (void)uid;
  lcdLine(1, "Look at camera"); delay(900);
  lcdLine(1, "Capturing face"); delay(900);
  lcdLine(1, "Verifying face"); delay(900);
  showResult(nextOk, nextOk ? "Attendance OK" : "Unknown card");
  nextOk = !nextOk;
  delay(1500);
}
#else
void runPresentation(const char *uid) {
  while (esp.available()) esp.read();  // drop stale bytes
  rxUsed = 0;
  esp.println(uid);
  Serial.print(F("Sent to ESP32: "));
  Serial.println(uid);

  unsigned long start = millis();
  char line[48];
  while (millis() - start < kReplyTimeoutMs) {
    if (!readEspLine(line, sizeof(line))) continue;
    Serial.print(F("From ESP32: "));
    Serial.println(line);
    if (strncmp(line, "MSG:", 4) == 0) {
      lcdLine(1, line + 4);
      Serial.print(F("ESP32: "));
      Serial.println(line + 4);
    } else if (strncmp(line, "OK:", 3) == 0) {
      showResult(true, line + 3);
      delay(1500);
      return;
    } else if (strncmp(line, "ERR:", 4) == 0) {
      showResult(false, line + 4);
      delay(1500);
      return;
    }
  }
  showResult(false, "No answer: ESP32?");  // wires, power, Wi-Fi or server
}
#endif
