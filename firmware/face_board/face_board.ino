
/*
  FACE BOARD v4 - plain 30-pin ESP32 + 2.4" parallel TFT (SPFD5408)

  Same cute face, now with:
    - brighter, more vivid colours (bolder eyes, stronger cheeks)
    - new mood "sleep" (closed eyes + Zzz)  -> used by "go to sleep" / "wake up"
    - fast talking mouth:  http://FACE_IP/mouth?s=0|1|2  (only the mouth is redrawn)
    - optional backlight control if you wired the LED pin to a GPIO (see BL_PIN)

  Moods: neutral, happy, sad, angry, surprised, alert, sleep
  WiFi control:  http://FACE_IP/face?mood=happy

  Arduino IDE: board "ESP32 Dev Module", ESP32 package 2.0.17, upload 115200.
  Before upload: unplug the ESP32-side wires on GPIO 2, 5, 12, 15.
  After "Done uploading": plug them back and press RST.
  Uses YOUR existing TFT_eSPI User_Setup.h. Do NOT change it.
*/

#include <TFT_eSPI.h>
#include <WiFi.h>
#include <WebServer.h>
#include <math.h>
#include "esp_system.h"

// ====== CHANGE THESE: must be the SAME WiFi your laptop and Eye Board use ======
const char* WIFI_SSID = "Dis";
const char* WIFI_PASS = "disha@bts";
// ===============================================================================

#define ROTATION        1
#define ENABLE_BLINK    0
#define ENABLE_LOOK     0
#define INVERT_DISPLAY  0
#define BL_PIN         -1

// ---------- colours ----------
#define RGB(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))

const uint16_t COL_BG    = 0xFFFF;
const uint16_t COL_EYE   = RGB(8, 14, 72);
const uint16_t COL_MOUTH = RGB(8, 14, 72);
const uint16_t COL_ALERT = RGB(255, 10, 10);
const uint16_t COL_PINK  = RGB(255, 80, 140);      // pink tongue unchanged
const uint16_t COL_BLUE  = RGB(100, 160, 255);     // blue cheek blush
const uint16_t COL_TEAR  = RGB(30, 150, 255);
const uint16_t COL_TEXT  = RGB(60, 60, 60);
const uint16_t COL_ZZZ   = RGB(40, 90, 230);

enum Mood { M_NEUTRAL, M_HAPPY, M_SAD, M_ANGRY, M_SURPRISED, M_ALERT, M_SLEEP, M_COUNT };

const char* MOOD_NAMES[M_COUNT] = {
  "neutral", "happy", "sad", "angry", "surprised", "alert", "sleep"
};

// ---------- layout (320 x 240 landscape) ----------
const int LEFT_X  = 90;
const int RIGHT_X = 230;
const int EYE_Y   = 98;
const int MOUTH_X = 160;
const int MOUTH_Y = 176;
const int SPR_W   = 116;
const int SPR_H   = 136;
const int SC_X    = SPR_W / 2;
const int SC_Y    = SPR_H / 2;

TFT_eSPI tft = TFT_eSPI();
TFT_eSprite spr = TFT_eSprite(&tft);
WebServer server(80);

int currentMood = M_NEUTRAL;
int lookX = 0;
int lookY = 0;

bool serverStarted = false;
bool wasConnected = false;
bool sprOk = false;

const char* bootReason = "";

unsigned long nextBlink = 0;
unsigned long nextLook = 0;

const char* resetReasonText() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:  return "power-on";
    case ESP_RST_SW:       return "software";
    case ESP_RST_PANIC:    return "CRASH";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:      return "watchdog";
    case ESP_RST_BROWNOUT: return "BROWNOUT (power dip)";
    default:               return "other";
  }
}

// ---------- small text at the bottom ----------
void drawStatus() {
  tft.fillRect(0, 214, 320, 26, COL_BG);
  tft.setTextColor(COL_TEXT, COL_BG);
  tft.setTextSize(1);
  tft.setCursor(8, 218);

  if (WiFi.status() == WL_CONNECTED) {
    tft.print("http://");
    tft.print(WiFi.localIP());
  } else {
    tft.print("WiFi connecting...");
  }

  tft.print("   mood: ");
  tft.print(MOOD_NAMES[currentMood]);

  tft.setCursor(8, 229);
  tft.print("last restart: ");
  tft.print(bootReason);
}

// ---------- drawing helpers (all inside the eye buffer) ----------
void thickLine(int x0, int y0, int x1, int y1, int w, uint16_t c) {
  float dx = x1 - x0, dy = y1 - y0;
  float len = sqrtf(dx * dx + dy * dy);

  if (len < 1) return;

  int nx = (int)(-dy / len * w / 2.0f);
  int ny = (int)(dx / len * w / 2.0f);

  spr.fillTriangle(
    x0 + nx, y0 + ny,
    x0 - nx, y0 - ny,
    x1 + nx, y1 + ny, c
  );

  spr.fillTriangle(
    x0 - nx, y0 - ny,
    x1 - nx, y1 - ny,
    x1 + nx, y1 + ny, c
  );

  spr.fillCircle(x0, y0, w / 2, c);
  spr.fillCircle(x1, y1, w / 2, c);
}

void drawEye(int cx, bool isLeft, bool closed) {
  uint16_t col = (currentMood == M_ALERT) ? COL_ALERT : COL_EYE;

  int ex = SC_X + lookX;
  int ey = SC_Y + lookY;

  spr.fillSprite(COL_BG);

  if (closed) {
    spr.fillRoundRect(SC_X - 30, SC_Y - 3, 60, 7, 3, col);

  } else if (currentMood == M_HAPPY) {
    spr.fillCircle(ex, ey + 10, 32, col);
    spr.fillCircle(ex, ey + 24, 32, COL_BG);

  } else {
    int w = 76, h = 96;
    int bigR = 10, smallR = 5, bx = -14, by = -22, sx = 13, sy = 22;

    if (currentMood == M_SURPRISED || currentMood == M_ALERT) {
      w = 86;
      h = 106;
      bigR = 12;
      smallR = 6;
      bx = -16;
      by = -25;
      sx = 15;
      sy = 25;
    }

    spr.fillRoundRect(ex - w / 2, ey - h / 2, w, h, w / 2, col);
    spr.fillCircle(ex + bx, ey + by, bigR, COL_BG);
    spr.fillCircle(ex + sx, ey + sy, smallR, COL_BG);

    if (currentMood == M_SAD) {
      int o = isLeft ? -1 : 1;

      thickLine(
        SC_X + o * 30, SC_Y - 50,
        SC_X - o * 26, SC_Y - 62,
        7, col
      );

      int tx = SC_X + o * 22;
      int ty = SC_Y + 58;

      spr.fillTriangle(
        tx, ty - 14,
        tx - 6, ty - 3,
        tx + 6, ty - 3,
        COL_TEAR
      );

      spr.fillCircle(tx, ty, 7, COL_TEAR);

    } else if (currentMood == M_ANGRY) {
      int o = isLeft ? -1 : 1;

      thickLine(
        SC_X + o * 30, SC_Y - 62,
        SC_X - o * 26, SC_Y - 50,
        7, col
      );
    }
  }

  spr.pushSprite(cx - SC_X, EYE_Y - SC_Y);
}

void drawBothEyes(bool closed) {
  if (!sprOk) return;

  drawEye(LEFT_X, true, closed);
  drawEye(RIGHT_X, false, closed);
}

// "Z z z" floating above the right eye
void drawZzz() {
  tft.setTextColor(COL_ZZZ);

  tft.setTextSize(4);
  tft.setCursor(228, 44);
  tft.print("Z");

  tft.setTextSize(3);
  tft.setCursor(256, 30);
  tft.print("z");

  tft.setTextSize(2);
  tft.setCursor(274, 18 + 12);
  tft.print("z");
}

// cheeks + mouth (drawn only when the mood changes)
void drawLowerFace() {
  tft.fillRect(0, 168, 320, 44, COL_BG);

  if (currentMood != M_ALERT) {
    uint16_t blush = COL_BLUE;

    if (currentMood == M_SAD)
      blush = RGB(110, 160, 255);

    if (currentMood == M_ANGRY)
      blush = RGB(255, 90, 80);

    tft.fillRoundRect(52, 176, 36, 14, 7, blush);
    tft.fillRoundRect(232, 176, 36, 14, 7, blush);
  }

  switch (currentMood) {

    case M_HAPPY:
      tft.fillCircle(MOUTH_X, MOUTH_Y - 2, 22, COL_MOUTH);
      tft.fillRect(MOUTH_X - 23, MOUTH_Y - 26, 46, 26, COL_BG);
      tft.fillCircle(MOUTH_X, MOUTH_Y + 12, 6, COL_PINK);
      break;

    case M_SAD:
      tft.fillCircle(MOUTH_X, MOUTH_Y + 14, 14, COL_MOUTH);
      tft.fillCircle(MOUTH_X, MOUTH_Y + 21, 14, COL_BG);
      break;

    case M_ANGRY:
      tft.fillRoundRect(MOUTH_X - 14, MOUTH_Y + 6, 28, 6, 3, COL_MOUTH);
      break;

    case M_SURPRISED:
      tft.fillCircle(MOUTH_X, MOUTH_Y + 8, 11, COL_MOUTH);
      tft.fillCircle(MOUTH_X, MOUTH_Y + 8, 6, COL_BG);
      break;

    case M_ALERT:
      tft.fillRoundRect(MOUTH_X - 18, MOUTH_Y + 6, 36, 7, 3, COL_ALERT);
      break;

    case M_SLEEP:
      tft.fillCircle(MOUTH_X, MOUTH_Y + 8, 6, COL_MOUTH);
      break;

    default:
      tft.fillCircle(MOUTH_X, MOUTH_Y, 14, COL_MOUTH);
      tft.fillCircle(MOUTH_X, MOUTH_Y - 7, 14, COL_BG);
      break;
  }
}

// open mouth while talking
void drawTalkMouth(int level) {
  tft.fillRect(MOUTH_X - 34, 152, 68, 52, COL_BG);

  uint16_t c = (currentMood == M_ALERT) ? COL_ALERT : COL_MOUTH;

  int w = (level == 1) ? 26 : 40;
  int h = (level == 1) ? 14 : 26;
  int top = MOUTH_Y - 4;

  tft.fillRoundRect(MOUTH_X - w / 2, top, w, h, h / 2, c);

  if (level == 2) {
    tft.fillCircle(MOUTH_X, top + h - 6, 6, COL_PINK);
  }
}

void setMood(int m) {
  currentMood = m;

  lookX = 0;
  lookY = 0;

  drawLowerFace();
  drawBothEyes(m == M_SLEEP);

  if (m == M_SLEEP)
    drawZzz();

  drawStatus();

  nextBlink = millis() + random(3000, 7000);
  nextLook = millis() + random(2000, 5000);
}

int moodFromName(String name) {
  name.toLowerCase();
  name.trim();

  if (name == "surprise")
    return M_SURPRISED;

  if (name == "sleeping" || name == "asleep")
    return M_SLEEP;

  for (int i = 0; i < M_COUNT; i++) {
    if (name == MOOD_NAMES[i])
      return i;
  }

  return -1;
}

// ---------- web pages ----------
void handleFace() {
  String m = "";

  if (server.hasArg("mood"))
    m = server.arg("mood");
  else if (server.hasArg("e"))
    m = server.arg("e");

  int idx = moodFromName(m);

  if (idx < 0) {
    server.send(
      400,
      "text/plain",
      "Unknown mood. Use: neutral, happy, sad, angry, surprised, alert, sleep"
    );
    return;
  }

  setMood(idx);

  server.send(200, "text/plain", String("OK ") + MOOD_NAMES[idx]);
}

void handleMouth() {
  int s = server.hasArg("s") ? server.arg("s").toInt() : 0;

  if (currentMood != M_SLEEP) {
    if (s <= 0)
      drawLowerFace();
    else
      drawTalkMouth(s >= 2 ? 2 : 1);
  }

  server.send(200, "text/plain", "OK");
}

void handleBright() {
#if BL_PIN >= 0
  int v = server.hasArg("v") ? server.arg("v").toInt() : 255;

  if (v < 0) v = 0;
  if (v > 255) v = 255;

  ledcWrite(0, v);

  server.send(200, "text/plain", String("OK brightness ") + v);
#else
  server.send(200, "text/plain", "Backlight pin not set (BL_PIN = -1)");
#endif
}

void handleRoot() {
  String s = "Face Board v4 is running.\nCurrent mood: ";

  s += MOOD_NAMES[currentMood];

  s += "\nTry: /face?mood=happy  (neutral, happy, sad, angry, surprised, alert, sleep)\n";
  s += "     /mouth?s=0|1|2   /bright?v=0-255\n";

  server.send(200, "text/plain", s);
}

// ---------- keep WiFi alive, start the server once connected ----------
void wifiWatch() {
  static unsigned long lastCheck = 0;

  if (millis() - lastCheck < 5000)
    return;

  lastCheck = millis();

  bool connected = (WiFi.status() == WL_CONNECTED);

  if (connected) {
    if (!serverStarted) {
      server.begin();
      serverStarted = true;

      Serial.print("Face Board ready: http://");
      Serial.println(WiFi.localIP());
    }
  } else {
    Serial.println("WiFi not connected - retrying...");
    WiFi.reconnect();
  }

  if (connected != wasConnected) {
    wasConnected = connected;
    drawStatus();
  }
}

void setup() {
  Serial.begin(115200);

  randomSeed(esp_random());

  bootReason = resetReasonText();

  Serial.print("Restart reason: ");
  Serial.println(bootReason);

#if BL_PIN >= 0
  ledcSetup(0, 5000, 8);
  ledcAttachPin(BL_PIN, 0);
  ledcWrite(0, 255);
#endif

  // 1) screen first
  tft.init();
  tft.setRotation(ROTATION);

  if (INVERT_DISPLAY)
    tft.invertDisplay(true);

  tft.fillScreen(COL_BG);

  sprOk = (spr.createSprite(SPR_W, SPR_H) != NULL);

  if (!sprOk)
    Serial.println("ERROR: not enough memory for the eye buffer");

  setMood(M_NEUTRAL);

  delay(500);

  // 2) WiFi in the background
  WiFi.mode(WIFI_STA);
  WiFi.setTxPower(WIFI_POWER_11dBm);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  server.on("/", handleRoot);
  server.on("/face", handleFace);
  server.on("/mouth", handleMouth);
  server.on("/bright", handleBright);
}

void loop() {
  server.handleClient();
  wifiWatch();

  unsigned long now = millis();
  (void)now;

#if ENABLE_BLINK
  if (now >= nextBlink && currentMood != M_SLEEP) {
    drawBothEyes(true);
    delay(110);
    drawBothEyes(false);

    nextBlink = millis() + random(3000, 7000);
  }
#endif

#if ENABLE_LOOK
  if (now >= nextLook && currentMood != M_SLEEP) {
    lookX = random(-6, 7);
    lookY = random(-4, 5);

    drawBothEyes(false);

    nextLook = millis() + random(2000, 5000);
  }
#endif
}
