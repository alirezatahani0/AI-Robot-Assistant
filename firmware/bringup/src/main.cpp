#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
#include <ArduinoOTA.h>
#include <math.h>
#include <driver/i2s.h>
#include <esp_system.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include "secrets.h"
#include "faces_bitmaps.h"

// ST7789 280x240: SCL=18 SDA=23 CS=5 DC=2 RES=17 BLK=32
static constexpr int PIN_SCK = 18;
static constexpr int PIN_MOSI = 23;
static constexpr int PIN_CS = 5;
static constexpr int PIN_DC = 2;
static constexpr int PIN_RST = 17;
static constexpr int PIN_BL = 32;

// INMP441 I2S RX (port 0): BCLK 26, WS 25, SD 34, L/R → GND
// Verified: SD on 34 works; 33 was silent on this wiring.
static constexpr int PIN_MIC_BCLK = 26;
static constexpr int PIN_MIC_WS = 25;
static constexpr int PIN_MIC_SD = 34;

// MAX98357A I2S TX (port 1): BCLK 27, LRC 14, DIN 22, SD_EN 13, VIN → 5V
static constexpr int PIN_SPK_BCLK = 27;
static constexpr int PIN_SPK_LRC = 14;
static constexpr int PIN_SPK_DIN = 22;
static constexpr int PIN_SPK_SD = 13;

static constexpr int W = 280;
static constexpr int H = 240;
static constexpr uint32_t HOLD_MS = 5000;
static constexpr int SAMPLE_RATE = 16000;
static constexpr int MIC_BLOCK = 256;  // 32-bit words (128 stereo frames)

static constexpr uint16_t COL_BG = 0x00E6;
static constexpr uint16_t COL_FACE = 0x4E5F;
static constexpr uint16_t COL_BAR = 0x07E0;
static constexpr uint16_t COL_BAR_BG = 0x2104;

Adafruit_ST7789 tft = Adafruit_ST7789(&SPI, PIN_CS, PIN_DC, PIN_RST);
static bool g_mic_ok = false;
static bool g_spk_ok = false;

static void wifi_ota_begin() {
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(OTA_HOSTNAME);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  const uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 25000) {
    delay(200);
    ArduinoOTA.handle();
  }
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WIFI: FAILED");
    return;
  }
  Serial.print("WIFI: ok ip=");
  Serial.println(WiFi.localIP());
  ArduinoOTA.setHostname(OTA_HOSTNAME);
  ArduinoOTA.setPassword(OTA_PASSWORD);
  ArduinoOTA.begin();
  Serial.println("OTA: ready");
}

static void hw_reset() {
  pinMode(PIN_RST, OUTPUT);
  digitalWrite(PIN_RST, HIGH);
  delay(50);
  digitalWrite(PIN_RST, LOW);
  delay(50);
  digitalWrite(PIN_RST, HIGH);
  delay(150);
}

static bool mic_begin() {
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  cfg.sample_rate = SAMPLE_RATE;
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
  // Try STEREO first; also keep RIGHT (L/R=GND quirk) path easy to A/B later.
  cfg.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
  cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
  cfg.dma_buf_count = 4;
  cfg.dma_buf_len = MIC_BLOCK;
  cfg.use_apll = false;
  cfg.tx_desc_auto_clear = false;
  cfg.fixed_mclk = 0;

  i2s_pin_config_t pins = {
      .mck_io_num = I2S_PIN_NO_CHANGE,
      .bck_io_num = PIN_MIC_BCLK,
      .ws_io_num = PIN_MIC_WS,
      .data_out_num = I2S_PIN_NO_CHANGE,
      .data_in_num = PIN_MIC_SD,
  };
  if (i2s_driver_install(I2S_NUM_0, &cfg, 0, nullptr) != ESP_OK) {
    Serial.println("MIC: driver install failed");
    return false;
  }
  if (i2s_set_pin(I2S_NUM_0, &pins) != ESP_OK) {
    Serial.println("MIC: set_pin failed");
    return false;
  }
  i2s_zero_dma_buffer(I2S_NUM_0);
  delay(300);  // INMP441 startup silence
  for (int i = 0; i < 8; ++i) {
    int32_t discard[MIC_BLOCK];
    size_t got = 0;
    i2s_read(I2S_NUM_0, discard, sizeof(discard), &got, 50 / portTICK_PERIOD_MS);
  }
  Serial.printf("MIC: I2S0 STEREO BCLK=%d WS=%d SD=%d @ %d Hz\n",
                PIN_MIC_BCLK, PIN_MIC_WS, PIN_MIC_SD, SAMPLE_RATE);
  return true;
}

static bool speaker_begin() {
  pinMode(PIN_SPK_SD, OUTPUT);
  digitalWrite(PIN_SPK_SD, HIGH);
  delay(10);

  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_TX);
  cfg.sample_rate = SAMPLE_RATE;
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  cfg.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
  cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
  cfg.dma_buf_count = 8;
  cfg.dma_buf_len = 256;
  cfg.use_apll = false;
  cfg.tx_desc_auto_clear = true;
  cfg.fixed_mclk = 0;

  i2s_pin_config_t pins = {
      .mck_io_num = I2S_PIN_NO_CHANGE,
      .bck_io_num = PIN_SPK_BCLK,
      .ws_io_num = PIN_SPK_LRC,
      .data_out_num = PIN_SPK_DIN,
      .data_in_num = I2S_PIN_NO_CHANGE,
  };
  if (i2s_driver_install(I2S_NUM_1, &cfg, 0, nullptr) != ESP_OK) {
    Serial.println("SPK: driver install failed");
    return false;
  }
  if (i2s_set_pin(I2S_NUM_1, &pins) != ESP_OK) {
    Serial.println("SPK: set_pin failed");
    return false;
  }
  i2s_zero_dma_buffer(I2S_NUM_1);
  Serial.printf("SPK: I2S1 TX BCLK=%d LRC=%d DIN=%d SD_EN=%d @ %d Hz\n",
                PIN_SPK_BCLK, PIN_SPK_LRC, PIN_SPK_DIN, PIN_SPK_SD, SAMPLE_RATE);
  return true;
}

static void speaker_beep(float freq_hz, uint32_t ms, float amplitude = 0.35f) {
  if (!g_spk_ok) return;
  const int n = (int)((SAMPLE_RATE * ms) / 1000);
  const float two_pi_f = 2.0f * (float)M_PI * freq_hz / (float)SAMPLE_RATE;
  const int16_t amp = (int16_t)(amplitude * 32767.0f);
  int16_t buf[512];
  size_t written = 0;
  int filled = 0;
  for (int i = 0; i < n; ++i) {
    const int16_t s = (int16_t)(sinf(two_pi_f * (float)i) * amp);
    buf[filled++] = s;
    buf[filled++] = s;
    if (filled >= 512 || i == n - 1) {
      i2s_write(I2S_NUM_1, buf, filled * sizeof(int16_t), &written, portMAX_DELAY);
      filled = 0;
      ArduinoOTA.handle();
    }
  }
}

struct MicStats {
  float peak01;
  int32_t raw_abs_peak;
  int samples;
  int32_t sample0;
};

static MicStats mic_read_stats() {
  MicStats out{0.0f, 0, 0, 0};
  int32_t raw[MIC_BLOCK];
  size_t bytes_read = 0;
  if (i2s_read(I2S_NUM_0, raw, sizeof(raw), &bytes_read, 50 / portTICK_PERIOD_MS) != ESP_OK) {
    return out;
  }
  const int n = (int)(bytes_read / sizeof(int32_t));
  if (n <= 0) return out;
  out.samples = n;
  out.sample0 = raw[0];

  int32_t peak = 0;
  int32_t raw_peak = 0;
  // Stereo interleaved words — take whichever slot carries the mic.
  for (int i = 0; i < n; ++i) {
    int32_t r = raw[i];
    if (r < 0) r = -r;
    if (r > raw_peak) raw_peak = r;
    int32_t s = raw[i] >> 8;  // 24-bit left-justified in 32-bit
    if (s < 0) s = -s;
    if (s > peak) peak = s;
  }
  out.raw_abs_peak = raw_peak;
  out.peak01 = (float)peak / 8388608.0f;
  return out;
}

static void draw_level_bar(float peak) {
  const int bar_y = H - 10;
  const int bar_h = 6;
  const int bar_x = 20;
  const int bar_w = W - 40;
  tft.fillRect(bar_x, bar_y, bar_w, bar_h, COL_BAR_BG);
  // Boost quiet speech for a visible bar during bring-up.
  int fill = (int)(peak * 6.0f * (float)bar_w);
  if (fill < 0) fill = 0;
  if (fill > bar_w) fill = bar_w;
  if (fill > 0) tft.fillRect(bar_x, bar_y, fill, bar_h, COL_BAR);
}

static void draw_face(FaceId id) {
  ArduinoOTA.handle();
  const uint8_t* bmp = FACE_BITMAPS[id];
  tft.drawBitmap(0, 0, bmp, FACE_BMP_W, FACE_BMP_H, COL_FACE, COL_BG);

  tft.setTextWrap(false);
  tft.setTextColor(COL_FACE, COL_BG);
  tft.setTextSize(2);
  const char* label = face_name(id);
  const int tw = (int)strlen(label) * 12;
  tft.setCursor((W - tw) / 2, H - 28);
  tft.print(label);
  ArduinoOTA.handle();
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println();
  Serial.printf("BOOT: faces + mic(STEREO) + speaker reset=%d\n", (int)esp_reset_reason());

  pinMode(PIN_BL, OUTPUT);
  digitalWrite(PIN_BL, HIGH);
  pinMode(0, INPUT_PULLUP);

  wifi_ota_begin();

  SPI.begin(PIN_SCK, -1, PIN_MOSI, PIN_CS);
  hw_reset();
  tft.init(240, 280, SPI_MODE3);
  tft.setSPISpeed(27000000);
  tft.setRotation(1);

  // Mic-only first to confirm STEREO. Speaker on BOOT only after meter runs.
  g_mic_ok = mic_begin();
  g_spk_ok = false;

  draw_face(FACE_HAPPY);

  if (g_mic_ok) {
    float best = 0.0f;
    Serial.println("MIC: 5s meter — speak now");
    const uint32_t t0 = millis();
    while (millis() - t0 < 5000) {
      ArduinoOTA.handle();
      MicStats s = mic_read_stats();
      if (s.peak01 > best) best = s.peak01;
      draw_level_bar(best > s.peak01 ? best : s.peak01);
      Serial.printf("mic peak=%.4f best=%.4f rawPeak=%ld raw0=0x%08lX\n",
                    s.peak01, best, (long)s.raw_abs_peak, (unsigned long)s.sample0);
      delay(80);
    }
    Serial.printf("MIC: warmup best=%.4f\n", best);
  }

  g_spk_ok = speaker_begin();
  if (g_spk_ok) Serial.println("SPK: press BOOT for beep");
}

void loop() {
  ArduinoOTA.handle();

  static FaceId cur = FACE_HAPPY;
  static uint32_t hold_started = 0;
  static bool ready = false;
  static uint32_t last_level_ms = 0;
  static uint32_t last_btn_ms = 0;
  static float smooth_peak = 0.0f;

  if (!ready) {
    hold_started = millis();
    ready = true;
  }

  if (g_spk_ok && digitalRead(0) == LOW && millis() - last_btn_ms > 800) {
    last_btn_ms = millis();
    Serial.println("SPK: BOOT → beep");
    speaker_beep(880.0f, 300, 0.35f);
  }

  if (g_mic_ok) {
    const MicStats s = mic_read_stats();
    smooth_peak = 0.7f * smooth_peak + 0.3f * s.peak01;
    if (millis() - last_level_ms >= 250) {
      last_level_ms = millis();
      Serial.printf("mic peak=%.4f rawPeak=%ld raw0=0x%08lX\n",
                    smooth_peak, (long)s.raw_abs_peak, (unsigned long)s.sample0);
      draw_level_bar(smooth_peak);
    }
  }

  if (millis() - hold_started < HOLD_MS) return;

  cur = (FaceId)((uint8_t)(cur + 1) % (uint8_t)FACE_COUNT);
  hold_started = millis();
  Serial.printf("face=%s\n", face_name(cur));
  draw_face(cur);
  draw_level_bar(smooth_peak);
}
