#pragma once

// Copy this file to config.h in the same folder.
// config.h is gitignored. Put the real Wi-Fi name, password, and device key there.
// Do not commit config.h. These values are placeholders, not a live secret.

#define WIFI_SSID "your-ssid"
#define WIFI_PASSWORD "your-password"
#define DEVICE_API_KEY "paste-the-key-shown-once-on-the-devices-page"
#define DEVICE_ID "classroom-node-01"
#define SERVER_BASE "http://192.168.1.10:8000"

// Baud rate of the UART link to the ESP32-CAM. Must match Serial.begin in camera_node.ino.
// Pins for that link are proposals and are set at the top of controller.ino (TO BE CONFIRMED).
#define CAMERA_BAUD 115200
