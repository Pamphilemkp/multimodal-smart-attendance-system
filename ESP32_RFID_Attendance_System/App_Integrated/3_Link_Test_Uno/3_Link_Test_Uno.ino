// LINK TEST, Arduino Uno side. Checks ONLY the two wires between the boards (no card, no Wi-Fi, no server).
// Wiring (same as the app): Uno D3 (TX) -> level converter -> ESP32 GPIO 1 (RX); ESP32 GPIO 2 (TX) -> converter -> Uno D2 (RX); GND joined.
// Serial Monitor at 9600. Upload 4_Link_Test_ESP32 to the ESP32 at the same time.
#include <SoftwareSerial.h>

SoftwareSerial esp(2, 3);  // RX = D2, TX = D3
unsigned long lastSend = 0;
unsigned long counter = 0;
char buf[48];
byte used = 0;

void setup() {
  Serial.begin(9600);
  esp.begin(9600);
  Serial.println(F("Uno link test: sending PING every 2 s, listening for the ESP32"));
}

void loop() {
  if (millis() - lastSend >= 2000) {
    lastSend = millis();
    counter++;
    esp.print(F("PING "));
    esp.println(counter);
    Serial.print(F("Uno sent: PING "));
    Serial.println(counter);
  }
  while (esp.available()) {
    char c = (char)esp.read();
    if (c == '\r') continue;
    if (c == '\n') {
      buf[used] = '\0';
      used = 0;
      Serial.print(F("Uno received: "));
      Serial.println(buf);
    } else if (used < sizeof(buf) - 1) {
      buf[used++] = c;
    }
  }
}
