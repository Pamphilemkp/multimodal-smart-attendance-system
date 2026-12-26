#include <Arduino.h>
#include <WiFi.h>
#include <atomic>
#include <ctype.h>
#include <string.h>
#include "esp_camera.h"
#include "esp_http_server.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "wifi_config.h"

// ===============================
// CAMERA PINS: ESP32-S3 OV3660
// ===============================

struct Pins {
  int pwdn, clk, sda, scl;
  int data[8];
  int vsync, href, pclk;
};

constexpr Pins pins {
  -1, 15, 4, 5,
  {11, 9, 8, 10, 12, 18, 17, 16},
  6, 7, 13
};

constexpr framesize_t modes[] = {
  FRAMESIZE_QVGA,
  FRAMESIZE_VGA,
  FRAMESIZE_SVGA,
  FRAMESIZE_XGA
};

std::atomic<int> selected{0};

httpd_handle_t controlServer = nullptr;
httpd_handle_t streamServer = nullptr;

bool cameraReady = false;
SemaphoreHandle_t cameraMutex = nullptr;

// ===============================
// ARDUINO UART
// ===============================

HardwareSerial ArduinoSerial(1);

#define CAMERA_RX 1
#define CAMERA_TX 2

// ===============================
// CAMERA INITIALIZATION
// ===============================

bool initCamera() {
  camera_config_t c{};

  c.pin_pwdn = pins.pwdn;
  c.pin_reset = -1;
  c.pin_xclk = pins.clk;
  c.pin_sccb_sda = pins.sda;
  c.pin_sccb_scl = pins.scl;

  c.pin_d0 = pins.data[0];
  c.pin_d1 = pins.data[1];
  c.pin_d2 = pins.data[2];
  c.pin_d3 = pins.data[3];
  c.pin_d4 = pins.data[4];
  c.pin_d5 = pins.data[5];
  c.pin_d6 = pins.data[6];
  c.pin_d7 = pins.data[7];

  c.pin_vsync = pins.vsync;
  c.pin_href = pins.href;
  c.pin_pclk = pins.pclk;

  c.ledc_timer = LEDC_TIMER_0;
  c.ledc_channel = LEDC_CHANNEL_0;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.jpeg_quality = 16;
  c.frame_size = FRAMESIZE_XGA;
  c.fb_location = CAMERA_FB_IN_PSRAM;
  c.fb_count = 2;
  c.grab_mode = CAMERA_GRAB_LATEST;

  if (!psramFound()) {
    Serial.println("PSRAM unavailable");
    return false;
  }

  esp_err_t err = esp_camera_init(&c);
  Serial.printf("Camera initialization: %s\n", esp_err_to_name(err));
  return err == ESP_OK;
}

// ===============================
// CAPTURE PHOTO WHEN RFID ARRIVES
// ===============================

void checkArduino() {
  if (!ArduinoSerial.available()) return;

  String uid = ArduinoSerial.readStringUntil('\n');
  uid.trim();
  uid.toUpperCase();

  if (uid.length() == 0 || uid.length() > 20) return;

  for (unsigned int i = 0; i < uid.length(); i++) {
    if (!isxdigit((unsigned char)uid[i])) {
      ArduinoSerial.println("ERR:" + uid);
      return;
    }
  }

  Serial.println("RFID received: " + uid);

  if (!cameraReady) cameraReady = initCamera();

  if (!cameraReady) {
    ArduinoSerial.println("ERR:" + uid);
    return;
  }

  if (xSemaphoreTake(cameraMutex, pdMS_TO_TICKS(10000)) != pdTRUE) {
    ArduinoSerial.println("ERR:" + uid);
    return;
  }

  camera_fb_t *frame = esp_camera_fb_get();

  if (!frame) {
    Serial.println("Photo capture failed");
    xSemaphoreGive(cameraMutex);
    ArduinoSerial.println("ERR:" + uid);
    return;
  }

  Serial.printf("Photo captured: %u bytes\n", (unsigned int)frame->len);

  // The original program tests capture only; it does not save or upload the image.
  esp_camera_fb_return(frame);
  xSemaphoreGive(cameraMutex);

  ArduinoSerial.println("OK:" + uid);
  Serial.println("Camera response sent to Arduino");
}

// ===============================
// WEBPAGE
// ===============================

const char page[] = R"HTML(
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OV3660 Camera</title>
<style>
body {
  max-width: 820px;
  margin: 24px auto;
  padding: 0 12px;
  background: #121820;
  color: white;
  font-family: Arial;
}
img { width: 100%; background: black; }
button, select { padding: 10px; margin: 6px; }
</style>
</head>
<body>
<h1>ESP32-S3 OV3660 Camera</h1>
<img id="view" alt="Camera stream">
<p>
<select id="size">
<option>320 x 240</option>
<option>640 x 480</option>
<option>800 x 600</option>
<option>1024 x 768</option>
</select>
<button id="toggle">Stop</button>
</p>
<p id="msg"></p>
<script>
const view = document.querySelector('#view');
const size = document.querySelector('#size');
const toggle = document.querySelector('#toggle');
const msg = document.querySelector('#msg');

function start() {
  view.src = 'http://' + location.hostname + ':81/stream?t=' + Date.now();
  toggle.textContent = 'Stop';
}
function stop() {
  view.removeAttribute('src');
  toggle.textContent = 'Start';
}
toggle.onclick = () => {
  if (view.hasAttribute('src')) stop();
  else start();
};
size.onchange = async () => {
  try {
    const response = await fetch('/size?i=' + size.selectedIndex, {method: 'POST'});
    if (!response.ok) throw Error();
  } catch {
    msg.textContent = 'Resolution change failed';
  }
};
fetch('/size')
.then(r => r.text())
.then(i => {
  size.selectedIndex = Number(i);
  start();
})
.catch(() => {
  msg.textContent = 'Connection failed';
});
</script>
</body>
</html>
)HTML";

// ===============================
// STREAM HANDLER
// ===============================

esp_err_t stream(httpd_req_t *req) {
  if (!cameraReady) cameraReady = initCamera();

  if (!cameraReady) {
    return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR,
                               "Camera initialization failed");
  }

  esp_err_t err = httpd_resp_set_type(
    req, "multipart/x-mixed-replace; boundary=frame"
  );

  int active = -1;

  while (err == ESP_OK) {
    int requested = selected.load();

    if (xSemaphoreTake(cameraMutex, pdMS_TO_TICKS(5000)) != pdTRUE) {
      return ESP_FAIL;
    }

    sensor_t *sensor = esp_camera_sensor_get();

    if (requested != active) {
      if (!sensor || sensor->set_framesize(sensor, modes[requested]) != 0) {
        xSemaphoreGive(cameraMutex);
        return ESP_FAIL;
      }
      active = requested;
    }

    camera_fb_t *frame = esp_camera_fb_get();

    if (!frame) {
      xSemaphoreGive(cameraMutex);
      return ESP_FAIL;
    }

    char header[96];
    int n = snprintf(
      header, sizeof(header),
      "\r\n--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n",
      (unsigned int)frame->len
    );

    err = httpd_resp_send_chunk(req, header, n);

    if (err == ESP_OK) {
      err = httpd_resp_send_chunk(req, (const char *)frame->buf, frame->len);
    }

    esp_camera_fb_return(frame);
    xSemaphoreGive(cameraMutex);
  }

  return err;
}

// ===============================
// RESOLUTION CONTROL
// ===============================

esp_err_t sizeControl(httpd_req_t *req) {
  if (req->method == HTTP_POST) {
    char query[16];
    char value[4];

    if (httpd_req_get_url_query_str(req, query, sizeof(query)) != ESP_OK ||
        httpd_query_key_value(query, "i", value, sizeof(value)) != ESP_OK ||
        strlen(value) != 1 || value[0] < '0' || value[0] > '3') {
      return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Invalid resolution");
    }

    selected.store(value[0] - '0');
  }

  char reply[] = { char('0' + selected.load()), 0 };
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  return httpd_resp_sendstr(req, reply);
}

// ===============================
// HOME PAGE
// ===============================

esp_err_t home(httpd_req_t *req) {
  return httpd_resp_send(req, page, sizeof(page) - 1);
}

// ===============================
// START WEB SERVERS
// ===============================

bool startServers() {
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();

  if (httpd_start(&controlServer, &cfg) != ESP_OK) return false;

  cfg.server_port = 81;
  cfg.ctrl_port++;
  cfg.send_wait_timeout = 2;
  cfg.stack_size = 8192;

  bool ok = httpd_start(&streamServer, &cfg) == ESP_OK;

  httpd_uri_t routes[] = {
    {"/", HTTP_GET, home, nullptr},
    {"/size", HTTP_GET, sizeControl, nullptr},
    {"/size", HTTP_POST, sizeControl, nullptr},
    {"/stream", HTTP_GET, stream, nullptr}
  };

  for (auto &route : routes) {
    if (!ok) break;

    httpd_handle_t server =
      (route.handler == stream) ? streamServer : controlServer;

    ok = httpd_register_uri_handler(server, &route) == ESP_OK;
  }

  if (!ok) {
    if (streamServer) httpd_stop(streamServer);
    httpd_stop(controlServer);
    streamServer = nullptr;
    controlServer = nullptr;
  }

  return ok;
}

// ===============================
// SETUP
// ===============================

void setup() {
  Serial.begin(115200);

  ArduinoSerial.begin(9600, SERIAL_8N1, CAMERA_RX, CAMERA_TX);
  ArduinoSerial.setTimeout(2000);

  cameraMutex = xSemaphoreCreateMutex();
  if (!cameraMutex) {
    Serial.println("Camera mutex creation failed");
    while (true) delay(1000);
  }

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  WiFi.begin(wifiName, wifiPassword);

  Serial.println("Connecting to WiFi...");
}

// ===============================
// LOOP
// ===============================

void loop() {
  static uint32_t lastCheck = 0;
  static bool announced = false;

  if (WiFi.status() != WL_CONNECTED) {
    announced = false;
    delay(100);
    return;
  }

  if (!controlServer && millis() - lastCheck >= 1000) {
    lastCheck = millis();

    if (!startServers()) {
      Serial.println("Server startup failed");
      return;
    }
  }

  if (!announced && controlServer) {
    Serial.print("Camera webpage: http://");
    Serial.println(WiFi.localIP());
    announced = true;
  }

  checkArduino();
  delay(5);
}
