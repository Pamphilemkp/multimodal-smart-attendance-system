/*
  ESP32-S3-CAM camera check. Run this BEFORE controller.ino.
  No Wi-Fi, no Uno, no server: it only starts the camera and takes a JPEG every 3 seconds.

  Setup: copy ../../esp32-controller/camera_pins.candidate_esp32s3_eye.h next to this sketch as camera_pins.h
  (Arduino IDE: tab menu > New Tab > camera_pins.h, paste). Tools > Board: your ESP32-S3 board,
  Partition Scheme: Huge APP, PSRAM: match your module. Serial Monitor at 115200.

  What you should see every 3 seconds:
    Frame 1: 31254 bytes, JPEG header OK
  Failure messages say what to try next. Nothing is stored or sent.
*/
#include "esp_camera.h"
#include "camera_pins.h"

bool startCamera() {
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
    Serial.println("PSRAM found");
  } else {
    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
    config.fb_location = CAMERA_FB_IN_DRAM;
    config.fb_count = 1;
    Serial.println("PSRAM NOT found: check Tools > PSRAM for your module (OPI for N8R8/N16R8, QSPI for R2)");
  }
  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init FAILED, error 0x%x\n", (unsigned)err);
    Serial.println("0x105 = camera not found: wrong pins, loose camera ribbon, or no power. Try another pin map.");
    return false;
  }
  sensor_t *sensor = esp_camera_sensor_get();
  if (sensor != nullptr) {
    Serial.printf("Sensor found, id 0x%04x (OV3660 is 0x3660, OV2640 is 0x2642)\n", (unsigned)sensor->id.PID);
  }
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("Camera check");
  if (!startCamera()) {
    Serial.println("Stopping. Fix the camera first.");
    while (true) delay(1000);
  }
}

void loop() {
  static int count = 0;
  camera_fb_t *fb = esp_camera_fb_get();
  if (fb == nullptr) {
    Serial.println("No frame: check the camera ribbon and the supply (use a 5 V / 1 A source)");
  } else {
    bool header = fb->len > 4 && fb->buf[0] == 0xFF && fb->buf[1] == 0xD8;
    bool tail = fb->len > 4 && fb->buf[fb->len - 2] == 0xFF && fb->buf[fb->len - 1] == 0xD9;
    Serial.printf("Frame %d: %u bytes, JPEG header %s, end %s\n", ++count, (unsigned)fb->len, header ? "OK" : "BAD", tail ? "OK" : "BAD");
    esp_camera_fb_return(fb);
  }
  delay(3000);
}
