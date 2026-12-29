#pragma once

// CANDIDATE camera pin map for an ESP32-S3-CAM board with the camera header on G4..G18.
// This is the map published in the Arduino-ESP32 CameraWebServer example for CAMERA_MODEL_ESP32S3_EYE,
// and it matches the GPIO labels printed on the right-hand header of the board in your photo
// (G4, G5, G6, G7, G8, G9, G10, G11, G12, G13, G15, G16, G17, G18).
// IT IS NOT CONFIRMED FOR YOUR BOARD. Copy this file to camera_pins.h, then run tools/camera_check first.
// If camera_check fails, look up the exact board in the seller's documentation and edit these numbers.

#define CAM_PIN_PWDN  -1
#define CAM_PIN_RESET -1
#define CAM_PIN_XCLK  15
#define CAM_PIN_SIOD  4
#define CAM_PIN_SIOC  5
#define CAM_PIN_D0    11
#define CAM_PIN_D1    9
#define CAM_PIN_D2    8
#define CAM_PIN_D3    10
#define CAM_PIN_D4    12
#define CAM_PIN_D5    18
#define CAM_PIN_D6    17
#define CAM_PIN_D7    16
#define CAM_PIN_VSYNC 6
#define CAM_PIN_HREF  7
#define CAM_PIN_PCLK  13
