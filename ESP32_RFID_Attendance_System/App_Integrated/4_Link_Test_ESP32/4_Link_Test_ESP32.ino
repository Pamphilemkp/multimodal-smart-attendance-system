// LINK TEST, ESP32-S3 side. Checks ONLY the two wires between the boards (no Wi-Fi, camera or server).
// GPIO 1 = RX (from Uno D3 through the level converter), GPIO 2 = TX (to Uno D2 through the converter). 9600 baud.
// Serial Monitor at 115200. Upload 3_Link_Test_Uno to the Uno at the same time.
HardwareSerial Link(2);
unsigned long lastHello = 0;
unsigned long counter = 0;

void setup() {
  Serial.begin(115200);
  Link.begin(9600, SERIAL_8N1, 1, 2);
  Serial.println("ESP32 link test: answering PING with PONG, and sending HELLO every 3 s");
}

void loop() {
  if (millis() - lastHello >= 3000) {
    lastHello = millis();
    counter++;
    Link.print("HELLO ");
    Link.println(counter);
    Serial.print("ESP32 sent: HELLO ");
    Serial.println(counter);
  }
  if (Link.available()) {
    String line = Link.readStringUntil('\n');
    line.trim();
    if (line.length() > 0) {
      Serial.print("ESP32 received: ");
      Serial.println(line);
      if (line.startsWith("PING")) {
        Link.print("PONG ");
        Link.println(line.substring(5));
      }
    }
  }
}
