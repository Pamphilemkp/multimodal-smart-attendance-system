#pragma once

// READY FOR YOUR BUILD (ESP32-S3-CAM + Uno). Only edit the five lines marked  <== EDIT.
// Everything below them is already set for your parts. The pins are SUGGESTIONS: confirm them on your board.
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

// ---- ESP32-S3-CAM (OV3660) with the on-board camera -----------------------------------------------------
// Uncomment this block for the S3-CAM build. Camera pins go in camera_pins.h (separate file).
// These GPIOs are a SUGGESTION taken from the header labels visible on the board photo: confirm that
// G41, G42, G21, G1 and G2 are printed on YOUR board's header and are not used by anything else.
// Free choices if one is missing: 14, 47, 48. Avoid 0, 3, 19, 20, 43, 44, 45, 46 and the camera pins.
#define USE_ONBOARD_CAMERA 1
#define READER_RX_PIN 41    // Uno TX (through the 1k/2k divider) -> here
#define READER_TX_PIN 42    // here -> Uno RX (direct)
#define BUZZER_PIN 21       // optional, -1 if no buzzer
#define BUZZER_ACTIVE 1     // 1 active buzzer (beeps by itself when powered), 0 passive buzzer
#define GREEN_LED_PIN 1     // green LED through a resistor to GND
#define RED_LED_PIN 2       // red LED through a resistor to GND
