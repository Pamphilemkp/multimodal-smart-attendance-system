/*
  ESP32-CAM frame grabber. This is a proposal, not a verified board.

  Do not assume this board serves GET /capture. A CameraWebServer build on
  core 2.0.11 previously failed to boot. This sketch does not start that
  example and does not register a /capture route.

  When the controller sends SNAP and a newline on UART, take one fresh frame
  with esp_camera_fb_get and write:
    JPEG <byte_count>
    then the JPEG bytes
    END
  Return the frame buffer immediately. Do not store the photo.

  The AI-Thinker pin numbers below are the commonly published map. They are
  not confirmed on the boards for this project. The UART link to the
  ESP32-WROOM is also unconfirmed:
    CAM U0T / TX to WROOM RX
    CAM U0R / RX to WROOM TX
    common GND
  GPIO0 is grounded only to enter download mode. Confirm the supply against
  the board datasheet before applying 5 V.

  If a later firmware does serve HTTP, measure the real path with a browser
  or curl and put that exact URL on the device row. Leave the URL empty until
  then. The server will not guess /capture.
*/

#include "esp_camera.h"

// Commonly published AI-Thinker camera pins. Unconfirmed for this project.
#define CAM_PIN_PWDN 32
#define CAM_PIN_RESET -1
#define CAM_PIN_XCLK 0
#define CAM_PIN_SIOD 26
#define CAM_PIN_SIOC 27
#define CAM_PIN_D7 35
#define CAM_PIN_D6 34
#define CAM_PIN_D5 39
#define CAM_PIN_D4 36
#define CAM_PIN_D3 21
#define CAM_PIN_D2 19
#define CAM_PIN_D1 18
#define CAM_PIN_D0 5
#define CAM_PIN_VSYNC 25
#define CAM_PIN_HREF 23
#define CAM_PIN_PCLK 22

void setup() {
  Serial.begin(115200);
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
  config.grab_mode = CAMERA_GRAB_LATEST;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.jpeg_quality = 12;
  config.fb_count = 2;
  esp_camera_init(&config);
}

void loop() {
  if (!Serial.available()) {
    return;
  }
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line != "SNAP") {
    return;
  }
  camera_fb_t *frame = esp_camera_fb_get();
  if (frame == nullptr) {
    Serial.println("CAMERA_ERROR");
    return;
  }
  Serial.print("JPEG ");
  Serial.println(frame->len);
  Serial.write(frame->buf, frame->len);
  Serial.println();
  Serial.println("END");
  esp_camera_fb_return(frame);
}
