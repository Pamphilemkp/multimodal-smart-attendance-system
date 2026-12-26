#pragma once

// FOR ESP32_RFID_Attendance_System (Arduino D2/D3 SoftwareSerial, HC-SR04, RC522, LCD).
// Edit ONLY the five lines that end with EDIT in a comment. Everything else matches your team's wiring.
// Never commit this file after you type real values into it.

#define WIFI_SSID "your-ssid"   // <== EDIT
#define WIFI_PASSWORD "your-password"   // <== EDIT
#define DEVICE_API_KEY "paste-the-key-shown-once-on-the-devices-page"   // <== EDIT
#define DEVICE_ID "classroom-node-01"   // <== EDIT
// Production: https only. The host name must match the certificate on the server.
#define SERVER_BASE "https://attendance.example.org"   // <== EDIT
// Development on a closed bench network ONLY: uncomment to allow http://192.168.x.x:8000.
// Bench test on a closed network only (http://192.168.x.x:8000): remove the two slashes on the next line.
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

// Baud rate of the UART link to the ESP32-CAM. Must match Serial.begin in camera_node.ino.
// Pins for that link are proposals and are set at the top of controller.ino (TO BE CONFIRMED).
#define CAMERA_BAUD 115200

// ---- ESP32-S3-CAM, wiring of ESP32_RFID_Attendance_System ----------------------------------------------
#define USE_ONBOARD_CAMERA 1
#define READER_UID_ONLY 1    // the Arduino sends the bare card UID and reads MSG:/OK:/ERR: lines back
#define READER_BAUD 9600     // same as SoftwareSerial on the Arduino
#define READER_RX_PIN 1      // Arduino D3 (TX) through the 1k/2k divider -> GPIO 1
#define READER_TX_PIN 2      // GPIO 2 -> Arduino D2 (RX)
#define BUZZER_PIN -1        // the buzzer is on the Arduino (D5): nothing is driven here
#define GREEN_LED_PIN -1
#define RED_LED_PIN -1
