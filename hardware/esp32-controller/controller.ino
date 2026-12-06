/*
  ESP32-WROOM controller architecture.

  The board posts the Arduino's card line to the same API a physical node uses,
  polls the verification session, and drives the LCD, LEDs, and buzzer from the
  server result. It does not mark attendance by itself.

  Wi-Fi and the device key come from config.h, which is gitignored.
  Copy config.example.h to config.h on the machine that flashes the board.

  This file was not compiled here. The ESP32 core and the LCD part are not
  assumed to be installed. LCD model, LED pins, and buzzer pin are unconfirmed.

  Serial from the Arduino reader: 115200 8N1
    SCAN <event_id> <UID>
  Answer, after the line is accepted for HTTP retry:
    ACK <event_id>

  HTTP:
    POST /api/v1/device/rfid/scans
    Header X-Device-Key
    Body {"device_id","event_id","card_uid"}
    GET  /api/v1/device/sessions/{session_id}
  Do not send a timestamp. scanned_at is the server clock.

  On Wi-Fi loss, retry the same event_id. Do not mint a new one for a retry.
  NETWORK_ERROR is local. It is not a server result code. Never show success
  because a card was read or because HTTP connected.

  Success lamp and success beep only when result_code is FACE_VERIFIED and
  attendance_created is true. Pending is a waiting indication. Other completed
  codes are red and a failure beep, except ALREADY_MARKED which is a short
  neutral beep and both lamps off.
*/

#if __has_include("config.h")
#include "config.h"
#else
#error "Copy config.example.h to config.h. Do not commit the local file."
#endif

#include <WiFi.h>
#include <HTTPClient.h>

// Unconfirmed wiring. Change these only after the bench confirms the parts.
const int kGreenLedPin = 25;
const int kRedLedPin = 26;
const int kBuzzerPin = 27;
const unsigned long kPollMs = 500;
const unsigned long kHttpTimeoutMs = 10000;

HardwareSerial ReaderSerial(2);

char activeEventId[40];
char activeUid[32];
bool eventInFlight = false;

void setup() {
  Serial.begin(115200);
  ReaderSerial.begin(115200, SERIAL_8N1, 16, 17);
  pinMode(kGreenLedPin, OUTPUT);
  pinMode(kRedLedPin, OUTPUT);
  pinMode(kBuzzerPin, OUTPUT);
  lamps(false, false);
  showLine("Ready");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    showLine("Network error");
    networkError();
    delay(1000);
    return;
  }
  if (!eventInFlight && readScanLine()) {
    ReaderSerial.print("ACK ");
    ReaderSerial.println(activeEventId);
    eventInFlight = true;
  }
  if (eventInFlight) {
    postActiveScan();
  }
}

bool readScanLine() {
  if (!ReaderSerial.available()) {
    return false;
  }
  String line = ReaderSerial.readStringUntil('\n');
  line.trim();
  if (!line.startsWith("SCAN ")) {
    return false;
  }
  int split = line.indexOf(' ', 5);
  if (split < 0) {
    return false;
  }
  String eventId = line.substring(5, split);
  String uid = line.substring(split + 1);
  eventId.trim();
  uid.trim();
  if (eventId.length() == 0 || uid.length() == 0) {
    return false;
  }
  eventId.toCharArray(activeEventId, sizeof(activeEventId));
  uid.toCharArray(activeUid, sizeof(activeUid));
  return true;
}

void postActiveScan() {
  HTTPClient http;
  String url = String(SERVER_BASE) + "/api/v1/device/rfid/scans";
  if (!http.begin(url)) {
    networkError();
    return;
  }
  http.setTimeout(kHttpTimeoutMs);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_API_KEY);
  String body = String("{\"device_id\":\"") + DEVICE_ID + "\",\"event_id\":\"" + activeEventId + "\",\"card_uid\":\"" + activeUid + "\"}";
  int status = http.POST(body);
  if (status <= 0) {
    http.end();
    networkError();
    return;
  }
  String payload = http.getString();
  http.end();
  applyServerPayload(payload);
}

void applyServerPayload(const String &payload) {
  String code = jsonString(payload, "result_code");
  String message = jsonString(payload, "display_message");
  bool created = jsonBool(payload, "attendance_created");
  showLine(message.length() ? message.c_str() : code.c_str());
  if (code == "VERIFICATION_PENDING") {
    waiting();
    String sessionId = jsonString(payload, "session_id");
    if (sessionId.length()) {
      pollSession(sessionId);
    }
    return;
  }
  finishAttempt(code, created);
}

void pollSession(const String &sessionId) {
  unsigned long started = millis();
  while (millis() - started < 35000) {
    if (WiFi.status() != WL_CONNECTED) {
      networkError();
      return;
    }
    HTTPClient http;
    String url = String(SERVER_BASE) + "/api/v1/device/sessions/" + sessionId;
    if (!http.begin(url)) {
      networkError();
      return;
    }
    http.setTimeout(kHttpTimeoutMs);
    http.addHeader("X-Device-Key", DEVICE_API_KEY);
    int status = http.GET();
    if (status <= 0) {
      http.end();
      networkError();
      return;
    }
    String payload = http.getString();
    http.end();
    String code = jsonString(payload, "result_code");
    String state = jsonString(payload, "state");
    bool created = jsonBool(payload, "attendance_created");
    bool imageRequired = jsonBool(payload, "image_required");
    showLine(jsonString(payload, "display_message").c_str());
    if (state == "pending" || imageRequired || code == "VERIFICATION_PENDING") {
      waiting();
      delay(kPollMs);
      continue;
    }
    finishAttempt(code, created);
    return;
  }
  showLine("Session expired");
  failure();
  eventInFlight = false;
}

void finishAttempt(const String &code, bool created) {
  if (code == "FACE_VERIFIED" && created) {
    success();
  } else if (code == "ALREADY_MARKED") {
    neutral();
  } else if (code == "VERIFICATION_PENDING") {
    waiting();
    return;
  } else {
    failure();
  }
  eventInFlight = false;
}

void lamps(bool green, bool red) {
  digitalWrite(kGreenLedPin, green ? HIGH : LOW);
  digitalWrite(kRedLedPin, red ? HIGH : LOW);
}

void showLine(const char *text) {
  // The character LCD model is unconfirmed. Mirror the 16-character line here
  // once the part number is known. Serial is only a bench trace.
  Serial.println(text == nullptr ? "" : text);
}

void success() {
  lamps(true, false);
  tone(kBuzzerPin, 1800, 120);
  delay(1500);
  lamps(false, false);
}

void failure() {
  lamps(false, true);
  tone(kBuzzerPin, 220, 300);
  delay(1500);
  lamps(false, false);
}

void neutral() {
  lamps(false, false);
  tone(kBuzzerPin, 900, 60);
}

void waiting() {
  lamps(false, false);
  tone(kBuzzerPin, 1200, 40);
}

void networkError() {
  showLine("Network error");
  lamps(false, false);
  for (int i = 0; i < 3; i++) {
    digitalWrite(kRedLedPin, HIGH);
    delay(120);
    digitalWrite(kRedLedPin, LOW);
    delay(120);
  }
  tone(kBuzzerPin, 220, 300);
}

String jsonString(const String &payload, const char *key) {
  String needle = String("\"") + key + "\":";
  int at = payload.indexOf(needle);
  if (at < 0) {
    return "";
  }
  int value = at + needle.length();
  while (value < payload.length() && payload.charAt(value) == ' ') {
    value++;
  }
  if (value < payload.length() && payload.charAt(value) == '"') {
    int end = payload.indexOf('"', value + 1);
    if (end < 0) {
      return "";
    }
    return payload.substring(value + 1, end);
  }
  int end = value;
  while (end < payload.length() && payload.charAt(end) != ',' && payload.charAt(end) != '}') {
    end++;
  }
  return payload.substring(value, end);
}

bool jsonBool(const String &payload, const char *key) {
  return jsonString(payload, key) == "true";
}
