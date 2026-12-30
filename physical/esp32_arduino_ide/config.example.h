#pragma once
#define ATTENDANCE_CONFIG 1   // marker checked by the program: keep this line

// Settings of the ESP32-S3-CAM terminal.
// 1. Copy this file to  include/config.h  (same folder). config.h is ignored by git, so your Wi-Fi password and
//    device key are never committed.
// 2. Edit ONLY the five lines that end with EDIT in a comment.
// Never paste the Wi-Fi password or the device key into a chat or a screenshot.

#define WIFI_SSID "your-ssid"   // <== EDIT
#define WIFI_PASSWORD "your-password"   // <== EDIT
#define DEVICE_API_KEY "paste-the-key-shown-once-on-the-devices-page"   // <== EDIT
#define DEVICE_ID "classroom-node-01"   // <== EDIT  exactly the Device ID you typed on the Devices page
// Production: https only. The host name must match the certificate on the server.
#define SERVER_BASE "https://attendance.example.org"   // <== EDIT
// Bench test on a closed network only (SERVER_BASE "http://192.168.x.x:8000", no slash at the end):
// remove the two slashes in front of the next line. Never leave this on in a classroom.
// #define ALLOW_INSECURE_HTTP 1
// Time source for certificate date checks. Use your campus NTP server if the network blocks pool.ntp.org.
#define NTP_SERVER "pool.ntp.org"

// Root (or issuing) CA certificate that signed the server certificate, PEM, between the quotes.
// Get it from your certificate authority. For Let's Encrypt that is "ISRG Root X1"; confirm the
// fingerprint against the CA's own site before pasting it. This is a PUBLIC certificate, not a secret.
// An empty value makes the controller refuse https rather than skip verification.
#define ROOT_CA_PEM \
"-----BEGIN CERTIFICATE-----\n" \
"PASTE-THE-CA-CERTIFICATE-LINES-HERE\n" \
"-----END CERTIFICATE-----\n"

// ---- ESP32-S3-CAM wiring ----------------------------------------------
#define USE_ONBOARD_CAMERA 1
#define READER_UID_ONLY 1    // the Arduino sends the bare card UID and reads MSG:/OK:/ERR: lines back
#define READER_BAUD 9600     // same as SoftwareSerial on the Arduino
#define READER_RX_PIN 1      // Arduino D3 (TX) through the level converter -> this GPIO. Not sure? run the link test (physical/README.md)
#define READER_TX_PIN 2      // this GPIO -> level converter -> Arduino D2 (RX)
#define BUZZER_PIN -1        // the buzzer is on the Arduino (D5): nothing is driven here
#define GREEN_LED_PIN -1
#define RED_LED_PIN -1
