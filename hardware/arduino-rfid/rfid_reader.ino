/*
  RC522 reader for the Multimodal Smart Attendance System.

  This sketch reads a card and sends one serial line to the controller.
  It does not decide attendance, light a success lamp, or talk to the API.

  Confirmed pin plan for an Arduino Uno header:
    SDA / SS  D10
    SCK       D13
    MOSI      D11
    MISO      D12
    RST       D9
    IRQ       not connected
    3.3V      3.3V
    GND       GND

  The MFRC522 is a 3.3 V part. The Uno's SPI pins are 5 V logic.
  Direct connection is not safe until the breakout's level shifting
  has been measured on the bench. This sketch does not make that safe.

  Serial line to the controller, 115200 8N1, one line:
    SCAN <event_id> <UID>
  The same event_id is repeated until the controller answers:
    ACK <event_id>
  A new card presentation, after the previous card has left, gets a new id.
*/

#include <SPI.h>
#include <MFRC522.h>

const uint8_t kSsPin = 10;
const uint8_t kRstPin = 9;
const unsigned long kResendMs = 500;
const unsigned long kAbsentMs = 150;

MFRC522 reader(kSsPin, kRstPin);

char heldUid[32];
char eventId[24];
bool cardHeld = false;
bool acked = false;
unsigned long lastSendMs = 0;
unsigned long absentSinceMs = 0;
uint16_t bootSalt = 0;
uint16_t eventCounter = 0;

void setup() {
  Serial.begin(115200);
  bootSalt = analogRead(A0);
  SPI.begin();
  reader.PCD_Init();
  heldUid[0] = '\0';
  eventId[0] = '\0';
}

void loop() {
  readAck();
  if (!reader.PICC_IsNewCardPresent() || !reader.PICC_ReadCardSerial()) {
    noteCardAbsent();
    return;
  }
  absentSinceMs = 0;
  char uid[32];
  formatUid(reader.uid, uid, sizeof(uid));
  reader.PICC_HaltA();
  reader.PCD_StopCrypto1();
  if (uid[0] == '\0') {
    return;
  }
  if (cardHeld && strcmp(uid, heldUid) == 0) {
    resendIfNeeded();
    return;
  }
  startPresentation(uid);
  sendScan();
}

void noteCardAbsent() {
  if (!cardHeld) {
    return;
  }
  unsigned long now = millis();
  if (absentSinceMs == 0) {
    absentSinceMs = now;
    return;
  }
  if (now - absentSinceMs >= kAbsentMs) {
    cardHeld = false;
    acked = false;
    heldUid[0] = '\0';
    eventId[0] = '\0';
    absentSinceMs = 0;
  }
}

void startPresentation(const char *uid) {
  strncpy(heldUid, uid, sizeof(heldUid) - 1);
  heldUid[sizeof(heldUid) - 1] = '\0';
  cardHeld = true;
  acked = false;
  eventCounter++;
  snprintf(eventId, sizeof(eventId), "e%u-%u", bootSalt, eventCounter);
}

void resendIfNeeded() {
  if (acked) {
    return;
  }
  if (millis() - lastSendMs < kResendMs) {
    return;
  }
  sendScan();
}

void sendScan() {
  if (eventId[0] == '\0' || heldUid[0] == '\0') {
    return;
  }
  Serial.print("SCAN ");
  Serial.print(eventId);
  Serial.print(' ');
  Serial.println(heldUid);
  lastSendMs = millis();
}

void readAck() {
  if (!Serial.available()) {
    return;
  }
  char line[48];
  size_t used = 0;
  while (Serial.available() && used + 1 < sizeof(line)) {
    char ch = Serial.read();
    if (ch == '\n' || ch == '\r') {
      break;
    }
    line[used++] = ch;
  }
  line[used] = '\0';
  if (strncmp(line, "ACK ", 4) != 0) {
    return;
  }
  if (strcmp(line + 4, eventId) == 0) {
    acked = true;
  }
}

void formatUid(const MFRC522::Uid &uid, char *out, size_t outLen) {
  size_t used = 0;
  if (outLen == 0) {
    return;
  }
  for (byte i = 0; i < uid.size && used + 2 < outLen; i++) {
    snprintf(out + used, outLen - used, "%02X", uid.uidByte[i]);
    used += 2;
  }
  out[used] = '\0';
}
