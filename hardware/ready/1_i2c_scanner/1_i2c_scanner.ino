/*
  I2C scanner for the Uno. Use it to find the address of the LCD backpack.
  Wiring: LCD SDA -> A4, SCL -> A5, VCC -> 5V, GND -> GND. Open the Serial Monitor at 9600.
  Expect one line like "Found device at 0x27" (or 0x3F). Put that number in kLcdAddress in rfid_reader.ino.
*/
#include <Wire.h>

void setup() {
  Serial.begin(9600);
  Wire.begin();
  Serial.println("Scanning I2C...");
  int found = 0;
  for (byte address = 1; address < 127; address++) {
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) {
      Serial.print("Found device at 0x");
      if (address < 16) Serial.print('0');
      Serial.println(address, HEX);
      found++;
    }
  }
  if (found == 0) {
    Serial.println("Nothing found: check SDA/SCL, 5V, GND and the backpack solder joints.");
  }
  Serial.println("Done.");
}

void loop() {}
