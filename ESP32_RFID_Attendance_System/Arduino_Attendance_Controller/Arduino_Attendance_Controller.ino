#include <SPI.h>
#include <MFRC522.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <SoftwareSerial.h>

// RFID pins
#define RFID_SS 10
#define RFID_RST 9

// Ultrasonic pins
#define TRIG_PIN 6
#define ECHO_PIN 7

// Buzzer
#define BUZZER 5

// ESP32 communication
// Arduino RX = D2
// Arduino TX = D3
SoftwareSerial cameraSerial(2, 3);

// Components
MFRC522 rfid(RFID_SS, RFID_RST);
LiquidCrystal_I2C lcd(0x27, 16, 2);

unsigned long lastScan = 0;
const unsigned long scanDelay = 3000;

// Measure distance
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

// Read RFID UID
String readUID() {
  String uid = "";

  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) uid += "0";
    uid += String(rfid.uid.uidByte[i], HEX);
  }

  uid.toUpperCase();
  return uid;
}

void setup() {
  Serial.begin(9600);
  cameraSerial.begin(9600);

  // RFID
  SPI.begin();
  rfid.PCD_Init();

  // LCD
  lcd.init();
  lcd.backlight();

  // Ultrasonic
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);

  // Buzzer
  pinMode(BUZZER, OUTPUT);
  digitalWrite(BUZZER, LOW);

  lcd.setCursor(0, 0);
  lcd.print("Attendance Ready");
  lcd.setCursor(0, 1);
  lcd.print("Waiting Student");

  delay(2000);
  lcd.clear();
}

void loop() {
  float distance = getDistance();

  // Wait for student
  if (distance > 80) {
    lcd.setCursor(0, 0);
    lcd.print("Attendance Ready");
    lcd.setCursor(0, 1);
    lcd.print("Waiting Student ");
    return;
  }

  // Student detected
  lcd.setCursor(0, 0);
  lcd.print("Student Detected");
  lcd.setCursor(0, 1);
  lcd.print("Scan Your Card  ");

  // Avoid repeated scans
  if (millis() - lastScan < scanDelay) return;

  // Check RFID card
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  String uid = readUID();
  Serial.println("RFID UID: " + uid);

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Card Detected");
  lcd.setCursor(0, 1);
  lcd.print("Sending Photo...");

  // Send UID to ESP32 camera
  cameraSerial.println(uid);

  // Wait for ESP32 response
  String response = "";
  unsigned long startTime = millis();

  while (millis() - startTime < 15000) {
    if (cameraSerial.available()) {
      response = cameraSerial.readStringUntil('\n');
      response.trim();
      break;
    }
  }

  lcd.clear();

  if (response.startsWith("OK:")) {
    lcd.setCursor(0, 0);
    lcd.print("Photo Captured");
    lcd.setCursor(0, 1);
    lcd.print("Success!");
    tone(BUZZER, 1500, 200);
  } else {
    lcd.setCursor(0, 0);
    lcd.print("Camera Error");
    lcd.setCursor(0, 1);
    lcd.print("Try Again");
    tone(BUZZER, 500, 500);
  }

  lastScan = millis();

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();

  delay(1500);
}
