/*
  EYE BOARD SURVEILLANCE - ESP32-S3 N16R8 + OV7670  (works WITHOUT the laptop)

  The camera board watches by itself. When it sees movement it:
    1) takes a photo and sends it to your Telegram bot (with the time)
    2) turns the robot's face red (Face Board "alert"), then back to neutral
  While movement continues it keeps sending a new photo every ALERT_COOLDOWN_SECONDS.

    http://EYE_IP/          -> page that refreshes the picture
    http://EYE_IP/capture   -> one still photo

  Arduino IDE settings:
    Board: ESP32S3 Dev Module | Flash 16MB | PSRAM: OPI PSRAM
    USB CDC On Boot: Disabled (UART USB-C port) | ESP32 package 2.0.17 | Upload speed 115200

  KEEP THE TOKEN PRIVATE: never share this file or a screenshot of it once filled in.
*/

#include "esp_camera.h"
#include "img_converters.h"
#include "esp_http_server.h"
#include "esp_system.h"
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <time.h>

// ====== CHANGE THESE ======
const char* WIFI_SSID = "Dis";
const char* WIFI_PASS = "disha@bts";
const char* BOT_TOKEN = "8680737536:AAE1fPeT9TJFW9lV3pFrrIMwW9IhYfQOHLU";
const char* CHAT_ID   = "8859696595";
const char* FACE_IP   = "10.61.6.211";  // Set to the CURRENT Face Board IP from its TFT/Serial output
// ==========================

#define ALERT_COOLDOWN_SECONDS  10     // gap between photos while movement continues
#define MOTION_PIXEL_DIFF       28     // how different a spot must be (0-255)
#define MOTION_PERCENT          5.0    // % of spots that must change. Lower = more sensitive
#define PATROL_MINUTES          0      // >0 = also send a photo every N minutes
#define TZ_OFFSET_SECONDS       19800  // India = 19800 (5h30m)

// ---- OV7670 wiring on the S3 ----
#define PWDN_GPIO_NUM   -1
#define RESET_GPIO_NUM  -1
#define XCLK_GPIO_NUM   15
#define SIOD_GPIO_NUM    4
#define SIOC_GPIO_NUM    5
#define Y2_GPIO_NUM     11
#define Y3_GPIO_NUM      9
#define Y4_GPIO_NUM      8
#define Y5_GPIO_NUM     10
#define Y6_GPIO_NUM     12
#define Y7_GPIO_NUM     18
#define Y8_GPIO_NUM     17
#define Y9_GPIO_NUM     16
#define VSYNC_GPIO_NUM   6
#define HREF_GPIO_NUM    7
#define PCLK_GPIO_NUM   13

#define XCLK_HZ        10000000
#define FRAME_SIZE     FRAMESIZE_QVGA     // 320x240
#define JPEG_QUALITY   70

#define GRID_W 40
#define GRID_H 30

httpd_handle_t web_httpd = NULL;
uint8_t prevGray[GRID_W * GRID_H];
bool havePrev = false;
int  warmupChecks = 15;                    // ignore the first checks (camera auto-exposure settles)
unsigned long lastCheck = 0, lastAlert = 0, alertResetAt = 0, lastPatrol = 0, lastWifiTry = 0;
bool hasAlerted = false;

// ---------- small helpers ----------
String nowText() {
  struct tm t;
  if (getLocalTime(&t, 100)) {
    char buf[32];
    strftime(buf, sizeof(buf), "%d %b %H:%M:%S", &t);
    return String(buf);
  }
  return String("t+") + String((unsigned long)(millis() / 1000)) + "s";
}

String urlEncode(const String& s) {
  String out;
  const char* hex = "0123456789ABCDEF";
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (isalnum((unsigned char)c) || c == '-' || c == '_' || c == '.') out += c;
    else { out += '%'; out += hex[((unsigned char)c) >> 4]; out += hex[((unsigned char)c) & 15]; }
  }
  return out;
}

// ---------- Telegram ----------
bool telegramSendText(const String& text) {
  WiFiClientSecure client;
  client.setInsecure();                    // demo: do not check the server certificate
  client.setTimeout(15);
  if (!client.connect("api.telegram.org", 443)) { Serial.println("Telegram: connect failed"); return false; }
  String body = String("chat_id=") + CHAT_ID + "&text=" + urlEncode(text);
  client.print(String("POST /bot") + BOT_TOKEN + "/sendMessage HTTP/1.1\r\n"
               "Host: api.telegram.org\r\n"
               "Content-Type: application/x-www-form-urlencoded\r\n"
               "Content-Length: " + String((unsigned long)body.length()) + "\r\n"
               "Connection: close\r\n\r\n" + body);
  unsigned long t0 = millis();
  String status = "";
  while (client.connected() && millis() - t0 < 10000) {
    if (client.available()) { status = client.readStringUntil('\n'); break; }
    delay(10);
  }
  client.stop();
  Serial.println("Telegram text: " + status);
  return status.indexOf(" 200") > 0;
}

bool telegramSendPhoto(const uint8_t* jpg, size_t len, const String& caption) {
  WiFiClientSecure client;
  client.setInsecure();
  client.setTimeout(20);
  if (!client.connect("api.telegram.org", 443)) { Serial.println("Telegram: connect failed"); return false; }

  String boundary = "----EyeBoardBoundary7MA4YWxk";
  String head = "--" + boundary + "\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n" + CHAT_ID + "\r\n"
              + "--" + boundary + "\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n" + caption + "\r\n"
              + "--" + boundary + "\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"alert.jpg\"\r\n"
              + "Content-Type: image/jpeg\r\n\r\n";
  String tail = "\r\n--" + boundary + "--\r\n";
  size_t total = head.length() + len + tail.length();

  client.print(String("POST /bot") + BOT_TOKEN + "/sendPhoto HTTP/1.1\r\n"
               "Host: api.telegram.org\r\n"
               "Content-Type: multipart/form-data; boundary=" + boundary + "\r\n"
               "Content-Length: " + String((unsigned long)total) + "\r\n"
               "Connection: close\r\n\r\n");
  client.print(head);

  size_t sent = 0;
  int stalls = 0;
  while (sent < len && stalls < 50) {
    size_t n = len - sent;
    if (n > 1024) n = 1024;
    size_t w = client.write(jpg + sent, n);
    if (w == 0) { stalls++; delay(20); continue; }
    sent += w;
  }
  client.print(tail);
  if (sent < len) { Serial.println("Telegram: upload stalled"); client.stop(); return false; }

  unsigned long t0 = millis();
  String status = "";
  while (client.connected() && millis() - t0 < 15000) {
    if (client.available()) { status = client.readStringUntil('\n'); break; }
    delay(10);
  }
  client.stop();
  Serial.println("Telegram photo: " + status);
  return status.indexOf(" 200") > 0;
}

bool sendSnapshot(const String& caption) {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) { Serial.println("snapshot: no frame"); return false; }
  uint8_t *jpg = NULL;
  size_t jpg_len = 0;
  bool ok = frame2jpg(fb, 80, &jpg, &jpg_len);
  esp_camera_fb_return(fb);
  if (!ok || jpg == NULL) { Serial.println("snapshot: JPEG failed"); return false; }
  bool sent = telegramSendPhoto(jpg, jpg_len, caption);
  free(jpg);
  return sent;
}

// ---------- Face Board ----------
bool testFaceBoard() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Face Board test skipped: Eye Board Wi-Fi is not connected.");
    return false;
  }
  HTTPClient http;
  http.setConnectTimeout(2500);
  http.setTimeout(2500);
  String url = String("http://") + FACE_IP + "/face?mood=neutral";
  Serial.print("Testing Face Board: ");
  Serial.println(url);
  http.begin(url);
  int code = http.GET();
  http.end();
  if (code > 0) {
    Serial.printf("Face Board reachable; HTTP status %d\n", code);
    return true;
  }
  Serial.printf("Face Board unreachable (HTTP error %d). Make sure both boards use the SAME Wi-Fi network/subnet and FACE_IP is current.\n", code);
  return false;
}

void faceMood(const char* mood) {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  http.setConnectTimeout(2000);
  http.setTimeout(2000);
  http.begin(String("http://") + FACE_IP + "/face?mood=" + mood);
  int code = http.GET();
  if (code <= 0) {
    Serial.printf("Face mood request failed (HTTP error %d), mood=%s\n", code, mood);
  }
  http.end();
}

// ---------- motion detection (no AI, just "did the picture change?") ----------
float checkMotion() {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) return -1;
  int stepX = fb->width / GRID_W;
  int stepY = fb->height / GRID_H;
  int changed = 0;
  for (int gy = 0; gy < GRID_H; gy++) {
    for (int gx = 0; gx < GRID_W; gx++) {
      size_t idx = ((size_t)(gy * stepY) * fb->width + (size_t)(gx * stepX)) * 2;
      uint16_t p = ((uint16_t)fb->buf[idx] << 8) | fb->buf[idx + 1];
      int r = (p >> 11) & 0x1F, g = (p >> 5) & 0x3F, b = p & 0x1F;
      uint8_t gray = (uint8_t)((r * 8 * 30 + g * 4 * 59 + b * 8 * 11) / 100);
      int i = gy * GRID_W + gx;
      if (havePrev && abs((int)gray - (int)prevGray[i]) > MOTION_PIXEL_DIFF) changed++;
      prevGray[i] = gray;
    }
  }
  esp_camera_fb_return(fb);
  bool hadPrev = havePrev;
  havePrev = true;
  if (!hadPrev) return 0;
  return 100.0f * changed / (GRID_W * GRID_H);
}

// ---------- web page + still photo ----------
static esp_err_t index_handler(httpd_req_t *req) {
  const char* html =
    "<html><body style='background:#111;color:#eee;font-family:sans-serif;text-align:center'>"
    "<h3>Eye Board</h3><img id='s' style='max-width:100%'>"
    "<script>"
    "var i=document.getElementById('s');"
    "function r(){i.src='/capture?t='+Date.now();}"
    "i.onload=function(){setTimeout(r,400);};"
    "i.onerror=function(){setTimeout(r,2000);};"
    "r();"
    "</script></body></html>";
  httpd_resp_set_type(req, "text/html");
  return httpd_resp_send(req, html, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t capture_handler(httpd_req_t *req) {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) { httpd_resp_send_500(req); return ESP_FAIL; }
  uint8_t *jpg = NULL;
  size_t jpg_len = 0;
  bool ok = frame2jpg(fb, JPEG_QUALITY, &jpg, &jpg_len);
  esp_camera_fb_return(fb);
  if (!ok || jpg == NULL) { httpd_resp_send_500(req); return ESP_FAIL; }
  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  esp_err_t res = httpd_resp_send(req, (const char*)jpg, jpg_len);
  free(jpg);
  return res;
}

void startServer() {
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.server_port = 80;
  config.stack_size  = 8192;
  httpd_uri_t index_uri   = { "/",        HTTP_GET, index_handler,   NULL };
  httpd_uri_t capture_uri = { "/capture", HTTP_GET, capture_handler, NULL };
  if (httpd_start(&web_httpd, &config) == ESP_OK) {
    httpd_register_uri_handler(web_httpd, &index_uri);
    httpd_register_uri_handler(web_httpd, &capture_uri);
  } else {
    Serial.println("ERROR: web server did not start");
  }
}

const char* resetReasonText() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:  return "power-on";
    case ESP_RST_SW:       return "software";
    case ESP_RST_PANIC:    return "CRASH (panic)";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:      return "watchdog";
    case ESP_RST_BROWNOUT: return "BROWNOUT (power dip)";
    default:               return "other";
  }
}

void setup() {
  Serial.begin(115200);
  Serial.println();
  Serial.println("BOOT: setup() reached");
  Serial.print("Last restart reason: ");
  Serial.println(resetReasonText());
  delay(1500);

  if (psramFound()) {
    Serial.print("PSRAM OK, size: ");
    Serial.println(ESP.getPsramSize());
  } else {
    Serial.println("WARNING: PSRAM NOT found. Set PSRAM = OPI PSRAM");
  }

  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = XCLK_HZ;
  config.pixel_format = PIXFORMAT_RGB565;
  config.frame_size   = FRAME_SIZE;
  config.jpeg_quality = 12;
  config.fb_count     = 1;
  config.fb_location  = CAMERA_FB_IN_PSRAM;
  config.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("CAMERA INIT FAILED, error 0x%x\n", err);
    Serial.println("0x105 = camera not found: check wires, pull-ups, XCLK.");
    return;
  }
  Serial.println("Camera init OK");

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting to WiFi");
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 60) {
    delay(500);
    Serial.print(".");
    tries++;
  }
  Serial.println();
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi FAILED. Check password, 2.4 GHz, and that the router is on.");
    return;
  }
  configTime(TZ_OFFSET_SECONDS, 0, "pool.ntp.org", "time.google.com");

  startServer();
  Serial.println("======================================");
  Serial.print("Eye Board ready:  http://");
  Serial.println(WiFi.localIP());
  Serial.print("Wi-Fi SSID: ");
  Serial.println(WIFI_SSID);
  Serial.print("Gateway: ");
  Serial.println(WiFi.gatewayIP());
  Serial.print("Subnet mask: ");
  Serial.println(WiFi.subnetMask());
  Serial.print("Signal strength: ");
  Serial.print(WiFi.RSSI());
  Serial.println(" dBm");
  Serial.print("Configured Face Board IP: ");
  Serial.println(FACE_IP);
  Serial.println("Open the Eye Board URL above on a device connected to the SAME Wi-Fi.");
  Serial.println("Checking Face Board endpoint now...");
  testFaceBoard();
  Serial.println("Surveillance is ARMED. Wave your hand in front of the camera.");
  Serial.println("======================================");

  telegramSendText(String("Eye Board surveillance is armed. View: http://") + WiFi.localIP().toString() + "/");
  lastPatrol = millis();
}

void loop() {
  unsigned long now = millis();

  // keep WiFi alive
  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastWifiTry > 10000) {
      lastWifiTry = now;
      Serial.println("Wi-Fi lost - reconnecting...");
      WiFi.disconnect();
      WiFi.begin(WIFI_SSID, WIFI_PASS);
    }
    delay(200);
    return;
  }

  // check for movement twice a second
  if (now - lastCheck >= 500) {
    lastCheck = now;
    float m = checkMotion();
    if (warmupChecks > 0) {
      warmupChecks--;
    } else if (m >= 2.0f) {
      Serial.printf("movement: %.1f%% changed\n", m);
    }
    bool cooledDown = !hasAlerted || (now - lastAlert >= ALERT_COOLDOWN_SECONDS * 1000UL);
    if (warmupChecks == 0 && m >= MOTION_PERCENT && cooledDown) {
      hasAlerted = true;
      Serial.println("ALERT! sending photo to Telegram...");
      faceMood("alert");
      sendSnapshot(String("ALERT: movement seen at ") + nowText() + " (" + String(m, 0) + "% of the picture changed)");
      lastAlert = millis();
      alertResetAt = millis() + 8000;
      havePrev = false;                      // start comparing fresh after the slow upload
    }
  }

  // robot's face back to normal
  if (alertResetAt && millis() > alertResetAt) {
    faceMood("neutral");
    alertResetAt = 0;
  }

#if PATROL_MINUTES > 0
  if (millis() - lastPatrol >= (unsigned long)PATROL_MINUTES * 60000UL) {
    lastPatrol = millis();
    sendSnapshot(String("Patrol photo at ") + nowText());
    havePrev = false;
  }
#endif
}
