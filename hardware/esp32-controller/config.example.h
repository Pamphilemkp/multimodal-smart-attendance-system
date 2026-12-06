#pragma once

// Copy this file to config.h in the same folder.
// config.h is gitignored. Put the real Wi-Fi name, password, and device key there.
// Do not commit config.h. These values are placeholders, not a live secret.

#define WIFI_SSID "your-ssid"
#define WIFI_PASSWORD "your-password"
#define DEVICE_API_KEY "paste-the-key-shown-once-on-the-devices-page"
#define DEVICE_ID "classroom-node-01"
// Production: https only. The host name must match the certificate on the server.
#define SERVER_BASE "https://attendance.example.org"
// Development on a closed bench network ONLY: uncomment to allow http://192.168.x.x:8000.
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
