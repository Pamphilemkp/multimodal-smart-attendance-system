/*
  ESP32-S3-CAM attendance terminal.
  This ONE program is shipped twice, byte for byte: physical/esp32_platformio (VS Code + PlatformIO) and
  physical/esp32_arduino_ide (Arduino IDE). physical/tools/sync_esp32.py keeps the two folders identical.

  What it does
    The Arduino reader sends the card UID over two wires. This board sends it to the attendance server,
    takes one photo with its own camera, uploads the photo and shows what the SERVER decided. It never
    decides attendance itself. Green lamp and success beep happen only for FACE_VERIFIED with
    attendance_created true.

  The two wires to the Arduino (UART2, READER_BAUD 9600 8N1, pins READER_RX_PIN / READER_TX_PIN in config.h)
    Arduino -> ESP32   <UID>            the bare card UID, one hex line
    Arduino -> ESP32   HB               every 3 s: "are you there?"
    ESP32 -> Arduino   HB:<w><s><c>     wifi, server, camera: 1 ok, 0 failed, - unknown
    ESP32 -> Arduino   MSG:<text>       progress for the Arduino LCD
    ESP32 -> Arduino   OK:<text>        attendance accepted (or already marked)
    ESP32 -> Arduino   ERR:<text>       anything else

  HTTP (X-Device-Key on every call, no timestamp is ever sent: the server clock decides)
    POST /api/v1/device/rfid/scans              {"device_id","event_id","card_uid"}
    POST /api/v1/device/sessions/{id}/image     multipart/form-data, field "image", file name frame.jpg
    GET  /api/v1/device/sessions/{id}           fallback poll only
    POST /api/v1/device/heartbeat               every 30 s while idle (also reports the Arduino link and the camera)

  Retry policy
    * Scan POST: on a network failure repeat with the SAME event_id (the server replays the stored answer,
      so a retry never creates a second session or a second attendance).
    * Image POST: up to kImageAttempts with the same frame.
    * A network failure is a local state (NETWORK_ERROR). It is never shown as success.

  Settings (Wi-Fi, server address, device id, device key) live in config.h. That file is not committed:
  copy config.example.h to config.h (PlatformIO: in include/, Arduino IDE: next to the .ino file).

  Arduino IDE settings (Tools menu): Board "ESP32S3 Dev Module", Partition Scheme "Huge APP (3MB No OTA/1MB SPIFFS)",
  PSRAM "Disabled" (works on every module; "OPI PSRAM" only if the module shield says R8, "QSPI PSRAM" if it says R2),
  USB CDC On Boot "Disabled" (Enabled only if the Serial Monitor stays empty), Upload Speed 460800.
  Board package: "esp32 by Espressif Systems" version 2.0.17 (newer 3.x packages were not tested with this program).
  PlatformIO: environment "app" (see platformio.ini). Serial Monitor: 115200 baud.

  STATUS: compiled, never run end to end on a real board by the author. See physical/README.md.
*/

#include <Arduino.h>

#include "config.h"
// The ESP32 library ships an unrelated config.h of its own. This marker, defined only in OUR config.h, turns
// "you forgot to create config.h" into one clear message instead of pages of strange errors.
#ifndef ATTENDANCE_CONFIG
#error "config.h not found or not ours: copy config.example.h to config.h and edit it (PlatformIO: in include/, Arduino IDE: next to the .ino file)."
#endif

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <time.h>

// PlatformIO compiles this as a normal C++ file, so every function used before its definition is declared here.
void answerArduinoHeartbeat();
void serviceReaderWhileOffline();
bool readScanLine();
void handleScan();
void runVerification(const String &sessionId);
bool initOnboardCamera();
bool captureFrame(uint8_t **out, size_t *outLen);
void syncClock();
String scanBody();
String baseUrl();
bool keyIsPlaceholder();
void printStatusLine();
int postJson(const char *path, const String &body, String &payload);
bool uploadFrame(const String &sessionId, const uint8_t *frame, size_t frameLen, String &payload);
void sendHeartbeat();
void finishAttempt(const String &code, bool created);
void endEvent(bool ok);
void beep(unsigned int frequency, unsigned long durationMs);
void lamps(bool green, bool red);
void showLine(const char *text);
void success();
void failure();
void neutral();
void waiting();
void networkError();
String jsonString(const String &payload, const char *key);
bool jsonBool(const String &payload, const char *key);

// ---- TLS -------------------------------------------------------------------------------------
// Production: SERVER_BASE starts with https:// and ROOT_CA_PEM holds the root (or issuing) CA that
// signed the server certificate. The certificate chain AND the host name are verified on every
// connection. This sketch never calls setInsecure() and never falls back from https to http.
// Development on a closed bench network may set ALLOW_INSECURE_HTTP 1 in config.h to use http://;
// that is refused for any https:// URL and must never be flashed to a classroom device.
#ifndef ALLOW_INSECURE_HTTP
#define ALLOW_INSECURE_HTTP 0
#endif
#ifndef NTP_SERVER
#define NTP_SERVER "pool.ntp.org"
#endif
#ifndef ROOT_CA_PEM
#define ROOT_CA_PEM ""
#endif
static WiFiClientSecure secureClient;
static WiFiClient plainClient;
static bool clockSet = false;

// ---- Wiring: TO BE CONFIRMED on the bench. These are the values this sketch assumes. ----
// Each pin can be overridden in config.h (see the ESP32-S3-CAM block in config.example.h).
// A lamp or buzzer pin of -1 means "not fitted": nothing is driven.
#ifndef GREEN_LED_PIN
#define GREEN_LED_PIN 25
#endif
#ifndef RED_LED_PIN
#define RED_LED_PIN 26
#endif
#ifndef BUZZER_PIN
#define BUZZER_PIN 27
#endif
#ifndef READER_RX_PIN
#define READER_RX_PIN 16   // Arduino TX -> here (needs the 1k/2k divider or a level shifter)
#endif
#ifndef READER_TX_PIN
#define READER_TX_PIN 17   // here -> Arduino RX
#endif
// 1 = active buzzer (makes its own tone when powered: driven on/off). 0 = passive buzzer (driven with tone()).
#ifndef BUZZER_ACTIVE
#define BUZZER_ACTIVE 0
#endif
// Link to the Arduino. Default: 115200 baud and the line protocol "SCAN <event_id> <UID>" / "ACK <event_id>".
// READER_UID_ONLY 1 = the protocol of ESP32_RFID_Attendance_System: the Arduino sends the bare card UID
// (one hex line) at READER_BAUD, this board makes the event id itself, and answers with lines
//   MSG:<status text>     progress (Look at camera, Capturing face, ...)
//   OK:<text>             attendance accepted (or already marked)
//   ERR:<text>            anything else
#ifndef READER_BAUD
#define READER_BAUD 115200
#endif
#ifndef READER_UID_ONLY
#define READER_UID_ONLY 0
#endif
const int kGreenLedPin = GREEN_LED_PIN;
const int kRedLedPin = RED_LED_PIN;
const int kBuzzerPin = BUZZER_PIN;
const int kReaderRxPin = READER_RX_PIN;
const int kReaderTxPin = READER_TX_PIN;
const int kCameraRxPin = 32;   // ESP32-CAM U0T -> here          (proposal, TO BE CONFIRMED)
const int kCameraTxPin = 33;   // here -> ESP32-CAM U0R          (proposal, TO BE CONFIRMED)

#ifndef CAMERA_BAUD
#define CAMERA_BAUD 115200
#endif
const unsigned long kHttpTimeoutMs = 10000;
const unsigned long kCameraHeaderMs = 5000;   // time for the camera to answer SNAP
const unsigned long kCameraByteGapMs = 2000;  // longest silence while the JPEG streams in
const size_t kMaxJpegBytes = 60000;           // the backend limit is larger; this is a RAM guard
const int kImageAttempts = 3;
const unsigned long kHeartbeatMs = 30000;

HardwareSerial ReaderSerial(2);
#ifndef USE_ONBOARD_CAMERA
HardwareSerial CameraSerial(1);
#endif

char activeEventId[40];
char activeUid[32];
bool eventInFlight = false;
int scanAttempts = 0;
String lastMessage;
const int kScanAttempts = 3;   // network failures on the first call; the same event_id is reused, so a retry never duplicates
unsigned long lastHeartbeatMs = 0;
// Link status reported to the Arduino (HB:<wifi><server><camera>) and to the server (heartbeat body).
bool cameraReady = false;
bool arduinoSeen = false;
unsigned long lastArduinoHbMs = 0;
unsigned long lastStatusMs = 0;
unsigned long readerRxBytes = 0;
char lastBeatState = '-';   // '-' not tried yet, '1' last heartbeat accepted, '0' last heartbeat failed

void setup() {
  Serial.begin(115200);
  if (strlen(ROOT_CA_PEM) > 0) {
    secureClient.setCACert(ROOT_CA_PEM);
  }
  secureClient.setTimeout(kHttpTimeoutMs / 1000);
  ReaderSerial.begin(READER_BAUD, SERIAL_8N1, kReaderRxPin, kReaderTxPin);
#ifdef USE_ONBOARD_CAMERA
  cameraReady = initOnboardCamera();
  if (!cameraReady) {
    Serial.println("Camera init failed: check camera_pins.h against your board's documentation");
  }
#else
  CameraSerial.begin(CAMERA_BAUD, SERIAL_8N1, kCameraRxPin, kCameraTxPin);
  cameraReady = true;  // an external camera board cannot be checked from here
#endif
  lastHeartbeatMs = millis() - kHeartbeatMs;  // first heartbeat right after Wi-Fi is up
  Serial.println();
  Serial.println("=== Attendance terminal (firmware app-integrated-2) ===");
  Serial.printf("Wi-Fi network : %s\n", WIFI_SSID);
  Serial.printf("Server        : %s\n", baseUrl().c_str());
  Serial.printf("Device id     : %s\n", DEVICE_ID);
  Serial.printf("Device key    : %s\n", keyIsPlaceholder() ? "NOT SET: still the example text, paste the key from the Devices page into config.h" : "set");
  Serial.printf("Plain http    : %s\n", baseUrl().startsWith("http://") ? (ALLOW_INSECURE_HTTP ? "allowed (bench test only)" : "REFUSED: add  #define ALLOW_INSECURE_HTTP 1  to config.h for a bench test") : "not used");
  Serial.printf("Arduino wires : RX GPIO%d, TX GPIO%d, %d baud\n", kReaderRxPin, kReaderTxPin, READER_BAUD);
  if (kGreenLedPin >= 0) pinMode(kGreenLedPin, OUTPUT);
  if (kRedLedPin >= 0) pinMode(kRedLedPin, OUTPUT);
  if (kBuzzerPin >= 0) pinMode(kBuzzerPin, OUTPUT);
  lamps(false, false);
  showLine("Starting");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

void loop() {
  printStatusLine();
  if (WiFi.status() != WL_CONNECTED) {
    serviceReaderWhileOffline();
    showLine("Device offline");
    networkError();
    delay(1000);
    return;
  }
  if (!clockSet) {
    syncClock();  // certificate validity needs the real date; until then every request would fail
  }
  if (!eventInFlight && readScanLine()) {
#if !READER_UID_ONLY
    ReaderSerial.print("ACK ");
    ReaderSerial.println(activeEventId);
#endif
    eventInFlight = true;
    scanAttempts = 0;
    showLine("Reading card");
  }
  if (eventInFlight) {
    handleScan();
    return;
  }
  if (millis() - lastHeartbeatMs > kHeartbeatMs) {
    sendHeartbeat();
    lastHeartbeatMs = millis();
  }
  showLine("Present card");
}

// ---------------------------------------------------------------------------------------------
// Reader line
// ---------------------------------------------------------------------------------------------

// "HB" from the Arduino every few seconds: answer with HB:<wifi><server><camera> (1 ok, 0 failed, - unknown).
void answerArduinoHeartbeat() {
  if (!arduinoSeen || millis() - lastArduinoHbMs > 10000) {
    Serial.println("Arduino link UP: HB received, the two wires work");
  }
  arduinoSeen = true;
  lastArduinoHbMs = millis();
  ReaderSerial.print("HB:");
  ReaderSerial.print(WiFi.status() == WL_CONNECTED ? '1' : '0');
  ReaderSerial.print(lastBeatState);
  ReaderSerial.println(cameraReady ? '1' : '0');
}

// While Wi-Fi is down the normal loop returns early. Keep answering the Arduino so it can show why.
void serviceReaderWhileOffline() {
#if READER_UID_ONLY
  if (readScanLine()) {
    ReaderSerial.println("ERR:Wi-Fi offline");
  }
#endif
}

bool readScanLine() {
  int waiting = ReaderSerial.available();
  if (waiting <= 0) {
    return false;
  }
  readerRxBytes += (unsigned long)waiting;
  String line = ReaderSerial.readStringUntil('\n');
  line.trim();
#if READER_UID_ONLY
  if (line == "HB") {
    answerArduinoHeartbeat();
    return false;
  }
#endif
  Serial.print("From Arduino: ");
  Serial.println(line);
#if READER_UID_ONLY
  line.toUpperCase();
  if (line.length() < 4 || line.length() > 20) {
    return false;
  }
  for (unsigned int i = 0; i < line.length(); i++) {
    if (!isxdigit((unsigned char)line[i])) {
      return false;
    }
  }
  static uint32_t bootSalt = esp_random();
  static uint32_t counter = 0;
  snprintf(activeEventId, sizeof(activeEventId), "%08lx-%lu", (unsigned long)bootSalt, (unsigned long)(++counter));
  line.toCharArray(activeUid, sizeof(activeUid));
  Serial.print("Card UID accepted from Arduino, event ");
  Serial.println(activeEventId);
  return true;
#endif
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

// ---------------------------------------------------------------------------------------------
// One card presentation: scan -> (pending) -> camera -> upload -> final answer
// ---------------------------------------------------------------------------------------------

void handleScan() {
  String payload;
  int status = postJson("/api/v1/device/rfid/scans", scanBody(), payload);
  Serial.print("Server answer to the card scan: HTTP ");
  Serial.println(status);
  if (status <= 0) {
    // No answer. Keep eventInFlight so loop() repeats this SAME event_id, a few times only: a late
    // success would otherwise photograph an empty doorway.
    networkError();
    if (++scanAttempts >= kScanAttempts) {
      showLine("Server unreachable");
      endEvent(false);
      return;
    }
    delay(500);
    return;
  }
  if (status == 401) {
    showLine("Device error");  // bad or revoked key, or the device is switched off on the server
    failure();
    endEvent(false);
    return;
  }
  String code = jsonString(payload, "result_code");
  String message = jsonString(payload, "display_message");
  if (code != "VERIFICATION_PENDING") {
    showLine(message.length() ? message.c_str() : code.c_str());
    finishAttempt(code, jsonBool(payload, "attendance_created"));
    return;
  }
  String sessionId = jsonString(payload, "session_id");
  if (sessionId.length() == 0) {
    showLine("Device error");
    failure();
    endEvent(false);
    return;
  }
  showLine("Look at camera");
  waiting();
  runVerification(sessionId);
}

void runVerification(const String &sessionId) {
  showLine("Capturing face");
  uint8_t *frame = nullptr;
  size_t frameLen = 0;
  if (!captureFrame(&frame, &frameLen)) {
    showLine("Camera error");
    failure();
    endEvent(false);  // the session expires on the server; nothing was uploaded
    return;
  }
  showLine("Verifying face");
  String payload;
  bool answered = false;
  for (int attempt = 0; attempt < kImageAttempts && !answered; attempt++) {
    answered = uploadFrame(sessionId, frame, frameLen, payload);
    if (!answered) {
      delay(300);
    }
  }
  free(frame);
  if (!answered) {
    networkError();
    showLine("Device offline");
    endEvent(false);
    return;
  }
  String code = jsonString(payload, "result_code");
  String message = jsonString(payload, "display_message");
  showLine(message.length() ? message.c_str() : code.c_str());
  if (code == "VERIFICATION_PENDING") {
    // Should not happen after an upload. Treat it as a failure rather than waiting forever.
    failure();
    endEvent(false);
    return;
  }
  finishAttempt(code, jsonBool(payload, "attendance_created"));
}

// ---------------------------------------------------------------------------------------------
// ESP32-CAM link
// ---------------------------------------------------------------------------------------------

#ifdef USE_ONBOARD_CAMERA
// ESP32-S3-CAM (OV3660): the camera is on this board, so there is no SNAP / JPEG / END link.
// Pin numbers differ between S3-CAM boards. They come from YOUR board's documentation, in
// camera_pins.h next to this file (see camera_pins.example.h). They are not guessed here.
#include "esp_camera.h"
#if __has_include("camera_pins.h")
#include "camera_pins.h"
#else
#error "USE_ONBOARD_CAMERA needs camera_pins.h. Copy camera_pins.example.h and fill in YOUR board's pins."
#endif

bool initOnboardCamera() {
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = CAM_PIN_D0;
  config.pin_d1 = CAM_PIN_D1;
  config.pin_d2 = CAM_PIN_D2;
  config.pin_d3 = CAM_PIN_D3;
  config.pin_d4 = CAM_PIN_D4;
  config.pin_d5 = CAM_PIN_D5;
  config.pin_d6 = CAM_PIN_D6;
  config.pin_d7 = CAM_PIN_D7;
  config.pin_xclk = CAM_PIN_XCLK;
  config.pin_pclk = CAM_PIN_PCLK;
  config.pin_vsync = CAM_PIN_VSYNC;
  config.pin_href = CAM_PIN_HREF;
  config.pin_sccb_sda = CAM_PIN_SIOD;
  config.pin_sccb_scl = CAM_PIN_SIOC;
  config.pin_pwdn = CAM_PIN_PWDN;
  config.pin_reset = CAM_PIN_RESET;
  config.xclk_freq_hz = 20000000;
  config.frame_size = FRAMESIZE_VGA;
  config.pixel_format = PIXFORMAT_JPEG;
  config.jpeg_quality = 12;
  if (psramFound()) {
    config.grab_mode = CAMERA_GRAB_LATEST;
    config.fb_location = CAMERA_FB_IN_PSRAM;
    config.fb_count = 2;
  } else {
    // No PSRAM seen: either the module has none or Tools > PSRAM is wrong. A single VGA JPEG still fits in RAM.
    Serial.println("PSRAM not found: the module has none, or the PSRAM setting does not match it (see physical/README.md). Using RAM for the camera buffer");
    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
    config.fb_location = CAMERA_FB_IN_DRAM;
    config.fb_count = 1;
  }
  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("esp_camera_init failed, error 0x%x\n", (unsigned)err);
    return false;
  }
  return true;
}

bool captureFrame(uint8_t **out, size_t *outLen) {
  // The first frames after idle are often stale or under-exposed: drop two, keep the third.
  for (int i = 0; i < 2; i++) {
    camera_fb_t *old = esp_camera_fb_get();
    if (old != nullptr) {
      esp_camera_fb_return(old);
    }
  }
  camera_fb_t *fb = esp_camera_fb_get();
  if (fb == nullptr) {
    return false;
  }
  bool whole = fb->format == PIXFORMAT_JPEG && fb->len > 4 && fb->len <= kMaxJpegBytes && fb->buf[0] == 0xFF &&
               fb->buf[1] == 0xD8 && fb->buf[fb->len - 2] == 0xFF && fb->buf[fb->len - 1] == 0xD9;
  if (!whole) {
    esp_camera_fb_return(fb);
    return false;
  }
  uint8_t *buffer = (uint8_t *)malloc(fb->len);
  if (buffer == nullptr) {
    esp_camera_fb_return(fb);
    return false;
  }
  memcpy(buffer, fb->buf, fb->len);
  *outLen = fb->len;
  esp_camera_fb_return(fb);  // the camera buffer is returned at once; the copy lives only until upload
  *out = buffer;
  return true;
}
#else
bool readCameraLine(String &line, unsigned long timeoutMs) {
  unsigned long started = millis();
  line = "";
  while (millis() - started < timeoutMs) {
    while (CameraSerial.available()) {
      char ch = (char)CameraSerial.read();
      if (ch == '\n') {
        line.trim();
        return true;
      }
      if (line.length() < 64) {
        line += ch;
      }
    }
    delay(1);
  }
  return false;
}

bool captureFrame(uint8_t **out, size_t *outLen) {
  while (CameraSerial.available()) {
    CameraSerial.read();  // drop boot text or a stale frame
  }
  CameraSerial.print("SNAP\n");
  String line;
  // Skip any non-header text (boot messages) until JPEG <n> or CAMERA_ERROR arrives.
  unsigned long started = millis();
  long expected = -1;
  while (millis() - started < kCameraHeaderMs) {
    if (!readCameraLine(line, kCameraHeaderMs - (millis() - started))) {
      break;
    }
    if (line == "CAMERA_ERROR") {
      return false;
    }
    if (line.startsWith("JPEG ")) {
      expected = line.substring(5).toInt();
      break;
    }
  }
  if (expected <= 0 || (size_t)expected > kMaxJpegBytes) {
    return false;
  }
  uint8_t *buffer = (uint8_t *)malloc((size_t)expected);
  if (buffer == nullptr) {
    return false;
  }
  size_t got = 0;
  unsigned long lastByte = millis();
  while (got < (size_t)expected && millis() - lastByte < kCameraByteGapMs) {
    int available = CameraSerial.available();
    if (available <= 0) {
      delay(1);
      continue;
    }
    size_t want = (size_t)available;
    if (want > (size_t)expected - got) {
      want = (size_t)expected - got;
    }
    got += CameraSerial.readBytes(buffer + got, want);
    lastByte = millis();
  }
  // A JPEG starts FF D8 and ends FF D9. Anything else is a damaged frame: do not upload it.
  bool whole = got == (size_t)expected && got > 4 && buffer[0] == 0xFF && buffer[1] == 0xD8 && buffer[got - 2] == 0xFF && buffer[got - 1] == 0xD9;
  if (!whole) {
    free(buffer);
    return false;
  }
  *out = buffer;
  *outLen = got;
  return true;
}

#endif  // USE_ONBOARD_CAMERA

// ---------------------------------------------------------------------------------------------
// HTTP
// ---------------------------------------------------------------------------------------------

// TLS certificates are only valid inside a date range, so the clock must be right before https works.
void syncClock() {
  static unsigned long lastTry = 0;
  if (lastTry != 0 && millis() - lastTry < 5000) {
    return;
  }
  lastTry = millis();
  configTime(0, 0, NTP_SERVER);
  time_t now = time(nullptr);
  clockSet = now > 1735689600;  // 2025-01-01. Anything earlier means NTP has not answered yet.
  if (!clockSet) {
    showLine("Setting clock");
  }
}

// SERVER_BASE without a trailing slash, so a typo like "http://host:8000/" cannot produce "//api/...".
String baseUrl() {
  String base = SERVER_BASE;
  while (base.endsWith("/")) {
    base.remove(base.length() - 1);
  }
  return base;
}

// True while config.h still holds the example text instead of a real key from the Devices page.
bool keyIsPlaceholder() {
  return strncmp(DEVICE_API_KEY, "paste-the-key", 13) == 0 || strlen(DEVICE_API_KEY) < 16;
}

// One line every 10 s: which parts work. The first thing to read when the dashboard says "Problem".
void printStatusLine() {
  if (millis() - lastStatusMs < 10000) {
    return;
  }
  lastStatusMs = millis();
  bool arduinoUp = arduinoSeen && millis() - lastArduinoHbMs < 10000;
  Serial.printf("Status | wifi=%s server=%s camera=%s arduino=%s | bytes from Arduino: %lu (RX GPIO%d, TX GPIO%d)\n",
                WiFi.status() == WL_CONNECTED ? "OK" : "NO", lastBeatState == '1' ? "OK" : (lastBeatState == '0' ? "NO" : "--"),
                cameraReady ? "OK" : "NO", arduinoUp ? "OK" : "NO", readerRxBytes, kReaderRxPin, kReaderTxPin);
  if (!arduinoUp && readerRxBytes == 0) {
    Serial.println("         Nothing has arrived from the Arduino. Check the wires, the level converter and the grounds, or run the link test (physical/README.md).");
  }
}

// Chooses the transport from the URL. https needs the CA; http is refused unless explicitly allowed.
bool beginRequest(HTTPClient &http, const String &url) {
  if (url.startsWith("https://")) {
    if (strlen(ROOT_CA_PEM) == 0 || !clockSet) {
      Serial.println("TLS not ready: CA certificate or clock missing");
      return false;
    }
    return http.begin(secureClient, url);
  }
  if (ALLOW_INSECURE_HTTP && url.startsWith("http://")) {
    return http.begin(plainClient, url);
  }
  Serial.println("Refusing plain http. Use https:// or set ALLOW_INSECURE_HTTP for bench testing only");
  return false;
}

String scanBody() {
  return String("{\"device_id\":\"") + DEVICE_ID + "\",\"event_id\":\"" + activeEventId + "\",\"card_uid\":\"" + activeUid + "\"}";
}

// Returns the HTTP status, or <= 0 when the request could not be completed at all.
int postJson(const char *path, const String &body, String &payload) {
  HTTPClient http;
  String url = baseUrl() + path;
  if (!beginRequest(http, url)) {
    return -1;
  }
  http.setTimeout(kHttpTimeoutMs);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_API_KEY);
  int status = http.POST(body);
  if (status <= 0) {
    // A failed TLS handshake (unknown CA, wrong host name, expired certificate, wrong clock) lands
    // here as a negative code. It is a NETWORK_ERROR: nothing is retried over plain http, and the
    // device key is never printed.
    char reason[100];
    secureClient.lastError(reason, sizeof(reason));
    Serial.print("Request failed, code ");
    Serial.print(status);
    Serial.print(", tls: ");
    Serial.println(reason);
  }
  payload = status > 0 ? http.getString() : String("");
  http.end();
  return status;
}

bool uploadFrame(const String &sessionId, const uint8_t *frame, size_t frameLen, String &payload) {
  const String boundary = "----attendanceFrame7a1c";
  String head = String("--") + boundary + "\r\nContent-Disposition: form-data; name=\"image\"; filename=\"frame.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n";
  String tail = String("\r\n--") + boundary + "--\r\n";
  size_t total = head.length() + frameLen + tail.length();
  uint8_t *body = (uint8_t *)malloc(total);
  if (body == nullptr) {
    return false;
  }
  memcpy(body, head.c_str(), head.length());
  memcpy(body + head.length(), frame, frameLen);
  memcpy(body + head.length() + frameLen, tail.c_str(), tail.length());
  HTTPClient http;
  String url = baseUrl() + "/api/v1/device/sessions/" + sessionId + "/image";
  bool ok = false;
  if (beginRequest(http, url)) {
    http.setTimeout(kHttpTimeoutMs);
    http.addHeader("Content-Type", String("multipart/form-data; boundary=") + boundary);
    http.addHeader("X-Device-Key", DEVICE_API_KEY);
    int status = http.POST(body, total);
    if (status > 0) {
      payload = http.getString();
      ok = status == 200;
      if (!ok) {
        // The server answered but refused (401, 404, 413, 422). That is not a network failure.
        payload = String("{\"result_code\":\"DEVICE_ERROR\",\"display_message\":\"Device error\",\"attendance_created\":false}");
        ok = true;
      }
    }
    http.end();
  }
  free(body);
  return ok;
}

void sendHeartbeat() {
  String payload;
  char body[160];
  long age = arduinoSeen ? (long)((millis() - lastArduinoHbMs) / 1000UL) : -1;
  snprintf(body, sizeof(body),
           "{\"reader_link_age_s\":%ld,\"camera_ready\":%s,\"wifi_rssi\":%d,\"uptime_s\":%lu,\"fw\":\"app-integrated-2\"}",
           age, cameraReady ? "true" : "false", (int)WiFi.RSSI(), (unsigned long)(millis() / 1000UL));
  int status = postJson("/api/v1/device/heartbeat", String(body), payload);
  lastBeatState = (status == 200) ? '1' : '0';
}

// ---------------------------------------------------------------------------------------------
// Feedback. Only the backend's decision selects success.
// ---------------------------------------------------------------------------------------------

void finishAttempt(const String &code, bool created) {
  if (code == "FACE_VERIFIED" && created) {
    success();
  } else if (code == "ALREADY_MARKED") {
    neutral();
  } else {
    // Every other code, including FACE_VERIFIED with attendance_created false, is a rejection.
    failure();
  }
  endEvent(code == "ALREADY_MARKED" || (code == "FACE_VERIFIED" && created));
}

// Closes the current card presentation and, in UID-only mode, tells the Arduino how it ended.
void endEvent(bool ok) {
#if READER_UID_ONLY
  String text = lastMessage.substring(0, 30);
  text.replace("\n", " ");
  ReaderSerial.print(ok ? "OK:" : "ERR:");
  ReaderSerial.println(text);
#else
  (void)ok;
#endif
  eventInFlight = false;
}

// One sound. Active buzzer: on for the duration (the pitch is fixed by the buzzer). Passive: tone().
void beep(unsigned int frequency, unsigned long durationMs) {
  if (kBuzzerPin < 0) {
    return;
  }
#if BUZZER_ACTIVE
  digitalWrite(kBuzzerPin, HIGH);
  delay(durationMs);
  digitalWrite(kBuzzerPin, LOW);
#else
  tone(kBuzzerPin, frequency, durationMs);
#endif
}

void lamps(bool green, bool red) {
  if (kGreenLedPin >= 0) digitalWrite(kGreenLedPin, green ? HIGH : LOW);
  if (kRedLedPin >= 0) digitalWrite(kRedLedPin, red ? HIGH : LOW);
}

void showLine(const char *text) {
  // The 20x4 LCD hangs on the Arduino (I2C). This board only sends it a line over the existing link:
  //   LCD 2 <text up to 20 characters>      (row 2 = the status row)
  // Serial is also a bench trace. Send/print only on change so the idle loop does not flood the link.
  static String last;
  String now = text == nullptr ? "" : String(text);
  if (now != last) {
    Serial.println(now);
#if READER_UID_ONLY
    if (eventInFlight) {
      ReaderSerial.print("MSG:");
      ReaderSerial.println(now.substring(0, 30));
    }
#else
    String shown = now.substring(0, 20);
    ReaderSerial.print("LCD 2 ");
    ReaderSerial.println(shown);
#endif
    last = now;
  }
  if (now.length() > 0 && now != "Present card") {
    lastMessage = now;
  }
}

void success() {
  lamps(true, false);
  beep(1800, 120);
  delay(1500);
  lamps(false, false);
}

void failure() {
  lamps(false, true);
  beep(220, 300);
  delay(1500);
  lamps(false, false);
}

void neutral() {
  lamps(false, false);
  beep(900, 60);
}

void waiting() {
  lamps(false, false);
  beep(1200, 40);
}

void networkError() {
  lamps(false, false);
  for (int i = 0; i < 3; i++) {
    if (kRedLedPin >= 0) digitalWrite(kRedLedPin, HIGH);
    delay(120);
    if (kRedLedPin >= 0) digitalWrite(kRedLedPin, LOW);
    delay(120);
  }
  beep(220, 300);
}

String jsonString(const String &payload, const char *key) {
  String needle = String("\"") + key + "\":";
  int at = payload.indexOf(needle);
  if (at < 0) {
    return "";
  }
  int value = at + needle.length();
  while (value < (int)payload.length() && payload.charAt(value) == ' ') {
    value++;
  }
  if (value < (int)payload.length() && payload.charAt(value) == '"') {
    int end = payload.indexOf('"', value + 1);
    if (end < 0) {
      return "";
    }
    return payload.substring(value + 1, end);
  }
  int end = value;
  while (end < (int)payload.length() && payload.charAt(end) != ',' && payload.charAt(end) != '}') {
    end++;
  }
  return payload.substring(value, end);
}

bool jsonBool(const String &payload, const char *key) {
  return jsonString(payload, key) == "true";
}
