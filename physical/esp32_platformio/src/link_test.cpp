// LINK TEST + WIRE FINDER, ESP32-S3 side. Tests ONLY the two wires to the Arduino: no Wi-Fi, camera or server.
// Upload physical/link_test/uno_link_test to the Arduino Uno at the same time. Serial Monitor: 115200 here, 9600 on the Uno.
//
// What it does, over and over, for every free GPIO in turn:
//   LISTEN  the Uno sends "PING n" every 300 ms. If this board hears it, the Uno TX wire is on that GPIO.
//   TALK    this board sends "PONG <gpio>" on that GPIO. The Uno prints which GPIO it heard, so you learn
//           which GPIO your Uno RX wire is on.
// When both are found it prints the two lines to copy into config.h.
#include <Arduino.h>

// Free GPIOs of an ESP32-S3-CAM (camera, flash, PSRAM, USB and the console pins are left out).
static const int kPins[] = {1, 2, 3, 14, 21, 38, 39, 40, 41, 42, 47, 48};
static const int kCount = sizeof(kPins) / sizeof(kPins[0]);
static const unsigned long kListenMs = 1200;
static const unsigned long kTalkMs = 1200;
HardwareSerial Link(2);
int rxFound = -1;
int index_ = 0;

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println();
  Serial.println("=== Link test and wire finder ===");
  Serial.println("Power the Uno with physical/link_test/uno_link_test uploaded. Do not tap cards. One round takes about 30 s.");
}

bool heardPing(int pin) {
  Link.end();
  Link.begin(9600, SERIAL_8N1, pin, -1);
  unsigned long start = millis();
  String line;
  bool got = false;
  while (millis() - start < kListenMs) {
    while (Link.available()) {
      char c = (char)Link.read();
      if (c == '\n') {
        line.trim();
        if (line.startsWith("PING")) {
          got = true;
        }
        line = "";
      } else if (line.length() < 40) {
        line += c;
      }
    }
    delay(2);
  }
  return got;
}

void talk(int pin) {
  Link.end();
  Link.begin(9600, SERIAL_8N1, -1, pin);
  unsigned long start = millis();
  while (millis() - start < kTalkMs) {
    Link.print("PONG ");
    Link.println(pin);
    delay(200);
  }
}

void loop() {
  int pin = kPins[index_];
  bool ping = heardPing(pin);
  if (ping) {
    rxFound = pin;
    Serial.printf("HEARD the Uno on GPIO%d  -> the Uno TX wire (Uno D3 side of the converter) is on GPIO%d\n", pin, pin);
  }
  talk(pin);
  index_++;
  if (index_ >= kCount) {
    index_ = 0;
    Serial.println("--- round finished ---");
    if (rxFound >= 0) {
      Serial.printf("Put this in config.h:   #define READER_RX_PIN %d\n", rxFound);
      Serial.println("For READER_TX_PIN: read the Uno Serial Monitor. The line 'GPIO nn heard' tells the pin to use.");
    } else {
      Serial.println("Heard nothing on any GPIO. Check: Uno powered and running uno_link_test, wire from Uno D3 to the converter,");
      Serial.println("converter powered on BOTH sides (3.3 V on LV, 5 V on HV), all grounds joined. If the two Uno wires are swapped, swap them.");
    }
    rxFound = -1;
  }
}
