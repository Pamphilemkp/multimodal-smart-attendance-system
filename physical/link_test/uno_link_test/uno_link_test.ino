// LINK TEST, Arduino Uno side. Tests ONLY the two wires to the ESP32: no card, no Wi-Fi, no server.
// Wiring (same as the app): Uno D3 (TX) -> level converter -> ESP32 GPIO; ESP32 GPIO -> converter -> Uno D2 (RX); GNDs joined.
// Serial Monitor at 9600. Upload physical/esp32_platformio with the "link_test" environment to the ESP32 at the same time.
//
// The Uno sends "PING n" all the time. The ESP32 tries every free GPIO and sends "PONG <gpio>" on each in turn.
// Whenever the Uno hears one, it prints "GPIO nn heard": nn is the ESP32 pin your Uno RX wire is on.
#include <SoftwareSerial.h>

SoftwareSerial esp(2, 3);  // RX = D2, TX = D3
unsigned long lastSend = 0;
unsigned long counter = 0;
unsigned long heard = 0;
char buf[48];
byte used = 0;

void setup() {
  Serial.begin(9600);
  esp.begin(9600);
  Serial.println(F("Uno link test: sending PING every 300 ms, listening for PONG from the ESP32"));
}

void loop() {
  if (millis() - lastSend >= 300) {
    lastSend = millis();
    counter++;
    esp.print(F("PING "));
    esp.println(counter);
  }
  while (esp.available()) {
    char c = (char)esp.read();
    if (c == '\r') continue;
    if (c == '\n') {
      buf[used] = '\0';
      used = 0;
      if (strncmp(buf, "PONG ", 5) == 0) {
        heard++;
        Serial.print(F("GPIO "));
        Serial.print(buf + 5);
        Serial.print(F(" heard (the ESP32 TX wire is on this GPIO). Count: "));
        Serial.println(heard);
      } else if (buf[0] != '\0') {
        Serial.print(F("Uno received something else: "));
        Serial.println(buf);
      }
    } else if (used < sizeof(buf) - 1) {
      buf[used++] = c;
    }
  }
}
