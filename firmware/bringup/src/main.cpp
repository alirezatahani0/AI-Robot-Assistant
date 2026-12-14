#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ArduinoOTA.h>
#include <math.h>
#include <string.h>
#include <time.h>
#include <driver/i2s.h>
#include <soc/i2s_struct.h>
#include <soc/gpio_sig_map.h>
#include <soc/gpio_struct.h>
#include <esp_system.h>
#include <esp_heap_caps.h>
#include <esp_wifi.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include <Fonts/FreeSans9pt7b.h>
#include <Fonts/FreeSansBold9pt7b.h>
#include <Fonts/FreeSansBold12pt7b.h>
#include <Fonts/FreeSansBold18pt7b.h>
#include <Fonts/FreeSansBold24pt7b.h>
#include "secrets.h"
#include "wifi_connected_pcm.h"
#include "face_player.h"  // pre-rendered full-face images and transition animations
#include "face_test_flow.h"

// Restored mic path from e4fc674 (level meter tracked speech), plus echo + WAV download.

static constexpr int PIN_SCK = 18;
static constexpr int PIN_MOSI = 23;
static constexpr int PIN_CS = 5;
static constexpr int PIN_DC = 2;
static constexpr int PIN_RST = 17;
static constexpr int PIN_BL = 32;

// INMP441: BCLK 26, WS 25, SD 35, L/R → GND
static constexpr int PIN_MIC_BCLK = 26;
static constexpr int PIN_MIC_WS = 25;
static constexpr int PIN_MIC_SD = 35;

// MAX98357A
static constexpr int PIN_SPK_BCLK = 27;
static constexpr int PIN_SPK_LRC = 14;
static constexpr int PIN_SPK_DIN = 22;
static constexpr int PIN_SPK_SD = 13;

// TTP223 touch pad: VCC 3V3, GND, SIG → GPIO 4. Default module is active HIGH.
static constexpr int PIN_TOUCH = 4;

static constexpr int W = 280;
static constexpr int H = 240;
static constexpr int SAMPLE_RATE = 16000;
static constexpr int MIC_SAMPLE_RATE = 16000;
static constexpr int MIC_BLOCK = 256;
static constexpr int ECHO_MS = 3000;

static constexpr uint16_t COL_BG = 0x00E6;
static constexpr uint16_t COL_FACE = 0x4E5F;
static constexpr uint16_t COL_PRICE_BG = 0x0861;   // deep teal
static constexpr uint16_t COL_PRICE_MUTED = 0x7BEF; // soft gray
static constexpr uint16_t COL_PRICE_VALUE = 0x07EF; // bright green

// Face geometry — shared by full draw + dirty-rect blink frames.
static constexpr int FACE_EYE_R = 40;
static constexpr int FACE_PUPIL_R = 15;
static constexpr int FACE_EYE_Y = 100;
static constexpr int FACE_EYE_LX = 92;
static constexpr int FACE_EYE_RX = 188;
// Classic ESP32 SPI max is 80 MHz; ST7789 commonly runs there.
static constexpr uint32_t TFT_SPI_HZ = 80000000;
// No artificial frame cap — redraw as fast as SPI allows while animating.
static constexpr uint32_t FACE_FRAME_MS = 0;
static constexpr float FACE_LOOK_MAX_X = 6.0f;  // subtle pupil wander
static constexpr float FACE_LOOK_MAX_Y = 4.0f;

Adafruit_ST7789 tft = Adafruit_ST7789(&SPI, PIN_CS, PIN_DC, PIN_RST);
static WebServer g_http(80);
static WiFiServer g_play_server(8080);  // host TTS push: PLAY + len + int16 PCM
static WiFiServer g_mic_server(8081);  // host listen pull: MIC1 + rate + int16 PCM
static bool g_mic_ok = false;
static bool g_spk_ok = false;
static int16_t* g_pcm = nullptr;
static int g_pcm_cap = 0;
static int g_pcm_count = 0;
static bool g_wav_ready = false;
// Stream TTS: small static chunk buffer (no large heap alloc). Cap length only.
static constexpr uint32_t PLAY_MAX_BYTES = (uint32_t)SAMPLE_RATE * 2 * 30;  // 30s
static constexpr int PLAY_CHUNK_SAMPLES = 1024;  // 64 ms @ 16 kHz
static int16_t g_play_chunk[PLAY_CHUNK_SAMPLES];
// Host polls GET /ptt — a TTP223 touch arms one robot-mic listen turn.
static volatile bool g_ptt_pending = false;
static uint32_t g_speak_until_ms = 0;
// Host GET /price?t=Bitcoin&v=$42922 — keep on LCD ~10s, then idle face.
static char g_price_title[28];
static char g_price_value[28];
static bool g_price_showing = false;
static uint32_t g_price_until_ms = 0;

// Idle googley-eyed face + smooth blink + emotion cycle.
enum BlinkPhase : uint8_t { BLINK_WAIT, BLINK_CLOSE, BLINK_HOLD, BLINK_OPEN };
enum FaceEmotion : uint8_t {
  EMO_HAPPY = 0,
  EMO_BORED,
  EMO_EXCITED,
  EMO_SLEEP,
  EMO_SAD,
  EMO_LISTEN,   // BOOT / mic open — attentive eyes
  EMO_THINK,    // waiting for model reply
  EMO_SPEAK,    // playing assistant audio
  EMO_COUNT
};
static constexpr uint32_t FACE_MORPH_MS = 550;  // smooth blend between emotions
// Iran Standard Time (UTC+3:30) — used when FACE_FAST_DAY is off.
static constexpr long FACE_TZ_OFFSET_SEC = 3 * 3600L + 30 * 60L;

// Test env (pio -e esp32dev_testday): one virtual day = 5 real minutes (288×).
// Real 45‑min tea → ~9.4s, real 10‑min nap → ~2.1s.
#ifndef FACE_FAST_DAY
#define FACE_FAST_DAY 0
#endif
// Real 24h IRST day modes (sleep/bored/happy/excited). Testday still uses FAST_DAY.
#ifndef FACE_MOOD_CYCLE
#define FACE_MOOD_CYCLE 1
#endif
#if FACE_FAST_DAY
static constexpr uint32_t FACE_VIRTUAL_DAY_MS = 5UL * 60UL * 1000UL;
static constexpr uint32_t FACE_DAY_SPEEDUP =
    (24UL * 60UL * 60UL * 1000UL) / FACE_VIRTUAL_DAY_MS;  // 288
static constexpr uint32_t FACE_TEA_MS =
    (45UL * 60UL * 1000UL) / FACE_DAY_SPEEDUP;
static constexpr uint32_t FACE_TEA_HOLD_MS = 2500;
static constexpr uint32_t FACE_IDLE_NAP_MS =
    (10UL * 60UL * 1000UL) / FACE_DAY_SPEEDUP;
static constexpr uint32_t FACE_MOOD_CHECK_MS = 400;
#else
static constexpr uint32_t FACE_TEA_MS = 45UL * 60UL * 1000UL;
static constexpr uint32_t FACE_TEA_HOLD_MS = 8000;
static constexpr uint32_t FACE_IDLE_NAP_MS = 10UL * 60UL * 1000UL;
static constexpr uint32_t FACE_MOOD_CHECK_MS = 20000;
#endif

// Continuous face knobs — lerped during emotion morphs.
struct EmotionStyle {
  float lid_base;     // resting eyelid 0..1
  float pupil_r;      // pupil radius px
  float look_y_bias;  // extra pupil droop
  float smile;        // -1 frown .. 0 flat .. +1 smile
  float mouth_w;      // half-width px
  float mouth_h;      // smile/mouth height px
  float blush_r;      // 0 = no blush
  float zzz;          // 0..1 sleep marks
};

static BlinkPhase g_blink_phase = BLINK_WAIT;
static uint32_t g_blink_phase_start_ms = 0;
static uint32_t g_blink_phase_dur_ms = 4000;
static float g_blink_amount = 0.0f;  // 0 = open, 1 = closed
static bool g_face_active = false;
static uint32_t g_face_last_draw_ms = 0;
static FaceEmotion g_emotion = EMO_HAPPY;
static uint32_t g_emotion_since_ms = 0;
static FaceEmotion g_emotion_from = EMO_HAPPY;
static FaceEmotion g_emotion_to = EMO_HAPPY;
static bool g_emotion_morphing = false;
static uint32_t g_morph_start_ms = 0;
static bool g_face_test = false;
static uint32_t g_face_test_start_ms = 0;
static EmotionStyle g_style = {};
static uint32_t g_last_activity_ms = 0;
static uint32_t g_next_tea_ms = 0;
static uint32_t g_reminder_until_ms = 0;
static uint32_t g_mood_check_ms = 0;
#if FACE_FAST_DAY
static uint32_t g_fast_day_epoch_ms = 0;
static int g_fast_hour_logged = -1;
#else
static int g_irst_hour_logged = -1;
#endif
// Subtle gaze — pupils drift toward random nearby targets.
static float g_look_x = 0.0f;
static float g_look_y = 0.0f;
static float g_look_tx = 0.0f;
static float g_look_ty = 0.0f;
static uint32_t g_look_retarget_ms = 0;
static float g_look_drawn_x = 999.0f;
static float g_look_drawn_y = 999.0f;
// Sleep-to-listen wake: left eye, pause, right eye, then a small yawn.
static bool g_waking = false;
static uint32_t g_wake_start_ms = 0;
static int g_anim_index = 0;
static uint32_t g_anim_started_ms = 0;
static float g_yawn = 0.0f;
static constexpr uint32_t WAKE_LEFT_START_MS = 320;
static constexpr uint32_t WAKE_LEFT_DUR_MS = 700;
static constexpr uint32_t WAKE_RIGHT_START_MS = 1180;
static constexpr uint32_t WAKE_RIGHT_DUR_MS = 700;
static constexpr uint32_t WAKE_BROW_MS = 1900;
static constexpr uint32_t WAKE_MOUTH_MS = 1960;
static constexpr uint32_t WAKE_YAWN_START_MS = 2040;
static constexpr uint32_t WAKE_YAWN_DUR_MS = 880;
static constexpr uint32_t WAKE_DONE_MS = 3050;

static void speaker_write_mono(const int16_t* pcm, int n);
static void draw_status(const char* msg);
static void draw_status2(const char* a, const char* b);
static void draw_price(const char* title, const char* value);
static void draw_idle_or_price();
static void draw_face(float blink01);
static void draw_face_features(float blink01);
static void face_show_emotion(FaceEmotion emotion);
static void draw_eyes(float blink01);
static void draw_mouth();
static void draw_blush();
static void draw_brows();
static void face_wake_apply(uint32_t elapsed_ms);
static void face_wake_finish();
static float face_wake_open(uint32_t elapsed_ms, uint32_t start_ms, uint32_t dur_ms);
static void face_reset_blink();
static void face_start_idle();
static void face_update_look(uint32_t now);
static void face_tick();
static void face_test_begin();
static void face_test_tick(uint32_t now);
static void face_begin_morph(FaceEmotion next);
static bool face_set_state(const char* state);
static void face_apply_style();
static void face_note_activity();
static void face_sfx_blink();
static void face_sfx_emotion(FaceEmotion e);
static void face_sfx_tea();
static FaceEmotion face_tod_emotion();
static FaceEmotion face_desired_emotion(uint32_t now);
static float face_effective_blink(float blink01);
static EmotionStyle face_style_for(FaceEmotion e);
static EmotionStyle face_style_lerp(const EmotionStyle& a, const EmotionStyle& b, float t);
static const char* face_emotion_name(FaceEmotion e);
static bool alloc_pcm_buffer();
static void center_gfx(const char* msg, const GFXfont* font, int baseline_y, uint16_t fg);

static bool read_exact(WiFiClient& client, uint8_t* dst, size_t n, uint32_t timeout_ms) {
  size_t got = 0;
  const uint32_t t0 = millis();
  while (got < n) {
    if (!client.connected()) return false;
    int avail = client.available();
    if (avail <= 0) {
      if (millis() - t0 > timeout_ms) return false;
      delay(1);
      yield();
      continue;
    }
    size_t chunk = (size_t)avail;
    if (chunk > n - got) chunk = n - got;
    int nread = client.read(dst + got, chunk);
    if (nread <= 0) {
      if (millis() - t0 > timeout_ms) return false;
      delay(1);
      continue;
    }
    got += (size_t)nread;
  }
  return true;
}

// Laptop pushes TTS: magic "PLAY" + uint32 LE byte length + int16 LE mono @ 16 kHz.
// Handshake: header OK → "RECV\n", then stream body to the amp in chunks, then "OK\n".
static void play_server_poll() {
  if (!g_spk_ok) return;
  WiFiClient client = g_play_server.available();
  if (!client) return;

  client.setNoDelay(true);
  client.setTimeout(20);

  // Do NOT draw before the TCP handshake — SPI TFT updates block long enough
  // that the host used to start sending PCM before RECV and then time out.
  uint8_t hdr[8];
  if (!read_exact(client, hdr, 8, 8000) || memcmp(hdr, "PLAY", 4) != 0) {
    client.print("ERR\n");
    client.stop();
    return;
  }
  const uint32_t nbytes =
      (uint32_t)hdr[4] | ((uint32_t)hdr[5] << 8) | ((uint32_t)hdr[6] << 16) | ((uint32_t)hdr[7] << 24);
  if (nbytes == 0 || nbytes > PLAY_MAX_BYTES || (nbytes & 1)) {
    client.print("ERR\n");
    client.stop();
    return;
  }

  client.print("RECV\n");
  client.flush();

  // No TFT draw here — start draining PCM immediately so TCP doesn't stall.
  if (g_mic_ok) {
    i2s_stop(I2S_NUM_0);
  }
  i2s_zero_dma_buffer(I2S_NUM_1);

  uint32_t got = 0;
  bool ok = true;
  // Per-chunk timeout: enough for Wi‑Fi stalls; overall capped by PLAY_MAX.
  const uint32_t chunk_timeout_ms = 8000;
  while (got < nbytes) {
    uint32_t want = nbytes - got;
    if (want > (uint32_t)(PLAY_CHUNK_SAMPLES * 2)) {
      want = (uint32_t)(PLAY_CHUNK_SAMPLES * 2);
    }
    if (!read_exact(client, (uint8_t*)g_play_chunk, want, chunk_timeout_ms)) {
      ok = false;
      break;
    }
    speaker_write_mono(g_play_chunk, (int)(want / sizeof(int16_t)));
    got += want;
  }

  if (ok) {
    int16_t z[128] = {0};
    speaker_write_mono(z, 128);
    client.print("OK\n");
  } else {
    client.print("ERR\n");
  }
  client.flush();
  client.stop();

  if (g_mic_ok) {
    i2s_start(I2S_NUM_0);
  }
  draw_idle_or_price();
}

static inline int16_t mic_word_to_i16(int32_t raw);

static void mic_server_poll() {
  if (!g_mic_ok) return;
  WiFiClient client = g_mic_server.available();
  if (!client) return;

  client.setNoDelay(true);
  uint8_t header[8];
  memcpy(header, "MIC1", 4);
  header[4] = (uint8_t)(MIC_SAMPLE_RATE & 0xff);
  header[5] = (uint8_t)((MIC_SAMPLE_RATE >> 8) & 0xff);
  header[6] = (uint8_t)((MIC_SAMPLE_RATE >> 16) & 0xff);
  header[7] = (uint8_t)((MIC_SAMPLE_RATE >> 24) & 0xff);
  client.write(header, sizeof(header));

  const uint32_t started = millis();
  int16_t out[MIC_BLOCK];

  while (client.connected() && millis() - started < 25000) {
    int32_t block[MIC_BLOCK];
    size_t bytes_read = 0;
    if (i2s_read(I2S_NUM_0, block, sizeof(block), &bytes_read, 40 / portTICK_PERIOD_MS) != ESP_OK) {
      continue;
    }
    int n = (int)(bytes_read / sizeof(int32_t));
    if (n <= 0) continue;

    int produced = 0;
    // Stereo frame: the even word is the left slot.
    for (int i = 0; i + 1 < n && produced < MIC_BLOCK; i += 2) {
      out[produced++] = mic_word_to_i16(block[i]);
    }
    if (produced > 0) {
      size_t wrote = client.write((const uint8_t*)out, (size_t)produced * sizeof(int16_t));
      if (wrote == 0) break;
    }
    // Keep HTTP alive so the listen face can update while the mic is streaming.
    g_http.handleClient();
    ArduinoOTA.handle();
  }
  client.stop();
}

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
  Serial.println("WIFI connected");
  Serial.print("WIFI: ok ip=");
  Serial.println(WiFi.localIP());
  // Local wall clock for daily moods (IRST = UTC+3:30).
  configTime(FACE_TZ_OFFSET_SEC, 0, "pool.ntp.org", "time.nist.gov");
  Serial.println("NTP: sync started (IRST)");
  ArduinoOTA.setHostname(OTA_HOSTNAME);
  ArduinoOTA.setPassword(OTA_PASSWORD);
  ArduinoOTA.begin();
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

static inline int16_t sat_i16(int32_t s) {
  if (s > 32767) s = 32767;
  if (s < -32768) s = -32768;
  return (int16_t)s;
}

// Live INMP441 slot is the even stereo word. Top 16 bits carry the sample.
static inline int16_t mic_word_to_i16(int32_t raw) {
  return sat_i16(raw >> 16);
}

static bool mic_begin() {
  // Exact bring-up that made the level meter track speech (e4fc674).
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  cfg.sample_rate = MIC_SAMPLE_RATE;
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
  cfg.bits_per_chan = I2S_BITS_PER_CHAN_32BIT;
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
  if (i2s_driver_install(I2S_NUM_0, &cfg, 0, nullptr) != ESP_OK) return false;
  if (i2s_set_pin(I2S_NUM_0, &pins) != ESP_OK) {
    i2s_driver_uninstall(I2S_NUM_0);
    return false;
  }
  i2s_zero_dma_buffer(I2S_NUM_0);
  delay(300);
  for (int i = 0; i < 8; ++i) {
    int32_t discard[MIC_BLOCK];
    size_t got = 0;
    i2s_read(I2S_NUM_0, discard, sizeof(discard), &got, 50 / portTICK_PERIOD_MS);
  }
  Serial.printf("MIC: stereo 32-bit SD=%d rate=%d\n", PIN_MIC_SD, MIC_SAMPLE_RATE);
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
  // APLL + Wi‑Fi on classic ESP32 often injects hash into I2S audio — keep off.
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
  if (i2s_driver_install(I2S_NUM_1, &cfg, 0, nullptr) != ESP_OK) return false;
  if (i2s_set_pin(I2S_NUM_1, &pins) != ESP_OK) return false;
  i2s_zero_dma_buffer(I2S_NUM_1);
  return true;
}

static void speaker_write_mono(const int16_t* pcm, int n) {
  if (!g_spk_ok || !pcm || n <= 0) return;
  int16_t stereo[512];
  size_t written = 0;
  int off = 0;
  while (off < n) {
    const int chunk = min(256, n - off);
    for (int i = 0; i < chunk; ++i) {
      stereo[i * 2] = pcm[off + i];
      stereo[i * 2 + 1] = pcm[off + i];
    }
    // Do not call OTA/Wi‑Fi handlers mid-buffer — that injects hash into the amp.
    i2s_write(I2S_NUM_1, stereo, chunk * 2 * sizeof(int16_t), &written, portMAX_DELAY);
    off += chunk;
  }
}

static void speaker_beep_amp(float hz, uint32_t ms, float amp) {
  if (!g_spk_ok || ms == 0) return;
  const int n = (SAMPLE_RATE * (int)ms) / 1000;
  int16_t buf[256];
  float ph = 0;
  const float step = 2.0f * (float)M_PI * hz / (float)SAMPLE_RATE;
  const float a = amp;
  int left = n;
  while (left > 0) {
    const int chunk = min(256, left);
    for (int i = 0; i < chunk; ++i) {
      buf[i] = (int16_t)(sinf(ph) * a);
      ph += step;
    }
    speaker_write_mono(buf, chunk);
    left -= chunk;
  }
}

static void speaker_beep(float hz, uint32_t ms) {
  speaker_beep_amp(hz, ms, 9000.0f);
}

// Phase-2 cartoon SFX (short; blocks briefly on the amp).
static void face_sfx_blink() {
  speaker_beep_amp(1400.0f, 28, 4500.0f);
}

static void face_sfx_emotion(FaceEmotion e) {
  if (e == EMO_EXCITED || e == EMO_SPEAK) {
    speaker_beep_amp(880.0f, 45, 7000.0f);
    speaker_beep_amp(1320.0f, 55, 7500.0f);
  } else if (e == EMO_SAD) {
    speaker_beep_amp(420.0f, 90, 6500.0f);
  } else if (e == EMO_HAPPY) {
    speaker_beep_amp(990.0f, 40, 5500.0f);
  } else if (e == EMO_LISTEN) {
    speaker_beep_amp(1100.0f, 30, 5000.0f);
  } else if (e == EMO_THINK) {
    speaker_beep_amp(520.0f, 40, 4500.0f);
  }
}

static void face_sfx_tea() {
  speaker_beep_amp(660.0f, 50, 7000.0f);
  speaker_beep_amp(880.0f, 50, 7500.0f);
  speaker_beep_amp(1175.0f, 70, 8000.0f);
}

// Proportional FreeSans — y is baseline (Adafruit GFX custom-font convention).
static void center_gfx(const char* msg, const GFXfont* font, int baseline_y, uint16_t fg) {
  if (!msg) msg = "";
  tft.setFont(font);
  tft.setTextWrap(false);
  tft.setTextSize(1);
  tft.setTextColor(fg);
  int16_t x1 = 0, y1 = 0;
  uint16_t w = 0, h = 0;
  tft.getTextBounds(msg, 0, baseline_y, &x1, &y1, &w, &h);
  const int x = max(0, (W - (int)w) / 2 - (int)x1);
  tft.setCursor(x, baseline_y);
  tft.print(msg);
}

static const GFXfont* pick_fitting_font(const char* msg, const GFXfont* fonts[], int nfonts) {
  int16_t x1 = 0, y1 = 0;
  uint16_t w = 0, h = 0;
  for (int i = 0; i < nfonts; ++i) {
    tft.setFont(fonts[i]);
    tft.setTextSize(1);
    tft.getTextBounds(msg, 0, 0, &x1, &y1, &w, &h);
    if ((int)w <= W - 16) return fonts[i];
  }
  return fonts[nfonts - 1];
}

static void draw_status(const char* msg) {
  g_face_active = false;
  tft.fillScreen(COL_BG);
  tft.setFont(&FreeSansBold18pt7b);
  center_gfx(msg, &FreeSansBold18pt7b, H / 2 + 6, COL_FACE);
  tft.setFont(nullptr);
}

static void draw_status2(const char* a, const char* b) {
  g_face_active = false;
  tft.fillScreen(COL_BG);
  center_gfx(a, &FreeSansBold18pt7b, H / 2 - 6, COL_FACE);
  center_gfx(b, &FreeSans9pt7b, H / 2 + 28, COL_FACE);
  tft.setFont(nullptr);
}

static void draw_price(const char* title, const char* value) {
  const char* t = (title && title[0]) ? title : "PRICE";
  const char* v = (value && value[0]) ? value : "--";

  g_face_active = false;
  tft.fillScreen(COL_PRICE_BG);
  tft.fillRect(0, 0, W, 6, COL_FACE);
  tft.fillRect(40, 100, W - 80, 2, COL_FACE);

  center_gfx("PRICE", &FreeSansBold9pt7b, 36, COL_PRICE_MUTED);

  const GFXfont* title_fonts[] = {&FreeSansBold18pt7b, &FreeSansBold12pt7b, &FreeSansBold9pt7b};
  center_gfx(t, pick_fitting_font(t, title_fonts, 3), 78, COL_FACE);

  const GFXfont* value_fonts[] = {&FreeSansBold24pt7b, &FreeSansBold18pt7b, &FreeSansBold12pt7b};
  center_gfx(v, pick_fitting_font(v, value_fonts, 3), 168, COL_PRICE_VALUE);

  center_gfx("TOUCH = next", &FreeSans9pt7b, H - 18, COL_PRICE_MUTED);
  tft.setFont(nullptr);
}

static float ease_smoothstep(float t) {
  if (t <= 0.0f) return 0.0f;
  if (t >= 1.0f) return 1.0f;
  return t * t * (3.0f - 2.0f * t);
}

static const char* face_emotion_name(FaceEmotion e) {
  switch (e) {
    case EMO_HAPPY: return "happy";
    case EMO_BORED: return "bored";
    case EMO_EXCITED: return "excited";
    case EMO_SLEEP: return "sleep";
    case EMO_SAD: return "sad";
    case EMO_LISTEN: return "listen";
    case EMO_THINK: return "think";
    case EMO_SPEAK: return "speak";
    default: return "?";
  }
}

static EmotionStyle face_style_for(FaceEmotion e) {
  EmotionStyle s = {};
  s.pupil_r = (float)FACE_PUPIL_R;
  s.mouth_w = 36.0f;
  s.mouth_h = 22.0f;
  switch (e) {
    case EMO_HAPPY:
      s.smile = 1.0f;
      s.blush_r = 6.0f;
      break;
    case EMO_BORED:
      s.lid_base = 0.42f;
      s.look_y_bias = 2.0f;
      s.smile = 0.0f;
      s.mouth_w = 28.0f;
      s.mouth_h = 8.0f;
      break;
    case EMO_EXCITED:
      s.pupil_r = (float)FACE_PUPIL_R + 4.0f;
      s.smile = 1.0f;
      s.mouth_w = 44.0f;
      s.mouth_h = 28.0f;
      s.blush_r = 8.0f;
      break;
    case EMO_SLEEP:
      s.lid_base = 1.0f;
      s.smile = 0.42f;
      s.mouth_w = 16.0f;
      s.mouth_h = 8.0f;
      s.blush_r = 7.0f;
      s.zzz = 0.0f;
      break;
    case EMO_SAD:
      s.pupil_r = (float)FACE_PUPIL_R - 2.0f;
      s.look_y_bias = 5.0f;
      s.smile = -1.0f;
      s.mouth_w = 30.0f;
      s.mouth_h = 22.0f;
      break;
    case EMO_LISTEN:
      // Wide attentive eyes, slight forward lean, small open mouth.
      s.pupil_r = (float)FACE_PUPIL_R + 3.0f;
      s.lid_base = 0.0f;
      s.look_y_bias = -1.5f;
      s.smile = 0.62f;
      s.mouth_w = 24.0f;
      s.mouth_h = 12.0f;
      s.blush_r = 7.0f;
      break;
    case EMO_THINK:
      // Very obvious “thinking”: heavy lids, pupils look hard aside, tiny flat mouth.
      s.pupil_r = (float)FACE_PUPIL_R - 2.0f;
      s.lid_base = 0.55f;
      s.look_y_bias = 2.0f;
      s.smile = 0.0f;
      s.mouth_w = 14.0f;
      s.mouth_h = 4.0f;
      s.blush_r = 0.0f;
      break;
    case EMO_SPEAK:
      // Bright eyes + bigger talking smile while reply plays.
      s.pupil_r = (float)FACE_PUPIL_R + 2.0f;
      s.lid_base = 0.0f;
      s.smile = 1.0f;
      s.mouth_w = 42.0f;
      s.mouth_h = 26.0f;
      s.blush_r = 7.0f;
      break;
    default:
      break;
  }
  return s;
}

static EmotionStyle face_style_lerp(const EmotionStyle& a, const EmotionStyle& b, float t) {
  EmotionStyle o;
  o.lid_base = a.lid_base + (b.lid_base - a.lid_base) * t;
  o.pupil_r = a.pupil_r + (b.pupil_r - a.pupil_r) * t;
  o.look_y_bias = a.look_y_bias + (b.look_y_bias - a.look_y_bias) * t;
  o.smile = a.smile + (b.smile - a.smile) * t;
  o.mouth_w = a.mouth_w + (b.mouth_w - a.mouth_w) * t;
  o.mouth_h = a.mouth_h + (b.mouth_h - a.mouth_h) * t;
  o.blush_r = a.blush_r + (b.blush_r - a.blush_r) * t;
  o.zzz = a.zzz + (b.zzz - a.zzz) * t;
  return o;
}

static void face_apply_style() {
  if (g_emotion_morphing) {
    const float raw =
        (float)(millis() - g_morph_start_ms) / (float)FACE_MORPH_MS;
    const float t = ease_smoothstep(raw);
    g_style = face_style_lerp(face_style_for(g_emotion_from),
                              face_style_for(g_emotion_to), t);
  } else {
    g_style = face_style_for(g_emotion);
  }
}

static void face_note_activity() {
  g_last_activity_ms = millis();
  // Push next tea reminder out from this interaction.
  g_next_tea_ms = g_last_activity_ms + FACE_TEA_MS;
}

#if FACE_FAST_DAY
// Virtual clock: millis epoch wraps every FACE_VIRTUAL_DAY_MS (= 24h).
static float face_virtual_hour() {
  if (g_fast_day_epoch_ms == 0) g_fast_day_epoch_ms = millis();
  const uint32_t in_day = (millis() - g_fast_day_epoch_ms) % FACE_VIRTUAL_DAY_MS;
  return 24.0f * (float)in_day / (float)FACE_VIRTUAL_DAY_MS;
}
#endif

static FaceEmotion face_tod_emotion() {
  int h = 12;
#if FACE_FAST_DAY
  const float vh = face_virtual_hour();
  h = (int)vh;
  if (h != g_fast_hour_logged) {
    g_fast_hour_logged = h;
    Serial.printf("FACE FAST-DAY: virtual %02d:%02d (5min=24h)\n", h,
                  (int)((vh - (float)h) * 60.0f));
  }
#else
  time_t now_sec = time(nullptr);
  if (now_sec < 1700000000LL) {
    // NTP not ready yet — stay cheerful.
    return EMO_HAPPY;
  }
  struct tm ti;
  localtime_r(&now_sec, &ti);
  h = ti.tm_hour;
  if (h != g_irst_hour_logged) {
    g_irst_hour_logged = h;
    Serial.printf("FACE DAY: IRST %02d:%02d mode=%s\n", h, ti.tm_min,
                  h < 6   ? "sleep"
                  : h < 10 ? "bored"
                  : h < 17 ? "happy"
                  : h < 21 ? "excited"
                           : "sleep");
  }
#endif
  if (h < 6) return EMO_SLEEP;     // late night
  if (h < 10) return EMO_BORED;    // morning sleepy
  if (h < 17) return EMO_HAPPY;    // daytime
  if (h < 21) return EMO_EXCITED;  // evening
  return EMO_SLEEP;                // wind-down
}

static bool face_in_conversation() {
  return g_waking || g_emotion == EMO_LISTEN || g_emotion == EMO_THINK ||
         g_emotion == EMO_SPEAK;
}

static float face_wake_open(uint32_t elapsed_ms, uint32_t start_ms, uint32_t dur_ms) {
  if (elapsed_ms <= start_ms) return 0.0f;
  if (elapsed_ms >= start_ms + dur_ms) return 1.0f;
  return ease_smoothstep((float)(elapsed_ms - start_ms) / (float)dur_ms);
}

static void face_wake_apply(uint32_t elapsed_ms) {
  if (elapsed_ms < WAKE_MOUTH_MS) {
    g_style = face_style_for(EMO_SLEEP);
    g_yawn = 0.0f;
    return;
  }
  if (elapsed_ms < WAKE_YAWN_START_MS + WAKE_YAWN_DUR_MS) {
    g_style = face_style_for(EMO_SLEEP);
    g_style.lid_base = 0.0f;
    if (elapsed_ms < WAKE_YAWN_START_MS) {
      g_yawn = 0.0f;
      return;
    }
    const float u = (float)(elapsed_ms - WAKE_YAWN_START_MS) / (float)WAKE_YAWN_DUR_MS;
    if (u < 0.35f) g_yawn = ease_smoothstep(u / 0.35f);
    else if (u < 0.62f) g_yawn = 1.0f;
    else g_yawn = 1.0f - ease_smoothstep((u - 0.62f) / 0.38f);
    return;
  }
  g_style = face_style_for(EMO_LISTEN);
  g_yawn = 0.0f;
}

static void face_wake_finish() {
  g_waking = false;
  g_yawn = 0.0f;
  g_emotion = EMO_LISTEN;
  g_emotion_from = g_emotion_to = EMO_LISTEN;
  g_emotion_morphing = false;
  g_style = face_style_for(EMO_LISTEN);
  g_look_tx = 0.0f;
  g_look_ty = -3.0f;
  g_look_x = g_look_tx;
  g_look_y = g_look_ty;
  face_reset_blink();
  draw_face(0.0f);
  Serial.println("FACE: wake -> listen");
}

static FaceEmotion face_desired_emotion(uint32_t now) {
  // Tea/break reminder wins while active.
  if (g_reminder_until_ms != 0 && (int32_t)(now - g_reminder_until_ms) < 0) {
    return EMO_EXCITED;
  }
#if !FACE_FAST_DAY
  // Quiet desk → nap. Disabled in FAST_DAY — scaled nap (~2s) was forcing
  // sleep over the whole compressed day cycle.
  if (g_last_activity_ms != 0 &&
      (now - g_last_activity_ms) >= FACE_IDLE_NAP_MS) {
    return EMO_SLEEP;
  }
#else
  (void)now;
#endif
  return face_tod_emotion();
}

static void face_begin_morph(FaceEmotion next) {
  if (next == g_emotion && !g_emotion_morphing) return;
  if (g_emotion_morphing && next == g_emotion_to) return;
  g_emotion_from = g_emotion_morphing ? g_emotion_to : g_emotion;
  g_emotion_to = next;
  g_emotion_morphing = true;
  g_morph_start_ms = millis();
  g_waking = (g_emotion_from == EMO_SLEEP && next == EMO_LISTEN);
  const FaceTransition tr = FACE_TRANSITIONS[face_transition_index(g_emotion_from, g_emotion_to)];
  face_show_frame(tft, tr.start);
  g_face_active = true;
  Serial.printf("FACE: transition %s -> %s\n", face_emotion_name(g_emotion_from),
                face_emotion_name(g_emotion_to));
}

// Host / BOOT conversation faces: listen | think | speak | idle.
static bool face_set_state(const char* state) {
  g_speak_until_ms = 0;
  g_price_showing = false;
  g_face_test = false;
  if (!state || state[0] == '\0') return false;
  if (strcasecmp(state, "idle") == 0 || strcasecmp(state, "happy") == 0) {
    face_start_idle();
    return true;
  }
  FaceEmotion next = EMO_HAPPY;
  if (strcasecmp(state, "listen") == 0 || strcasecmp(state, "listening") == 0) {
    next = EMO_LISTEN;
  } else if (strcasecmp(state, "think") == 0 || strcasecmp(state, "thinking") == 0) {
    next = EMO_THINK;
  } else if (strcasecmp(state, "speak") == 0 || strcasecmp(state, "speaking") == 0) {
    next = EMO_SPEAK;
  } else {
    return false;
  }
  face_note_activity();
  if (g_emotion_morphing && g_emotion_to == next) return true;
  if (!g_emotion_morphing && g_emotion == next) {
    face_show_emotion(next);
    return true;
  }
  face_begin_morph(next);
  return true;
}

// Resting lid from style, then blink closes the rest of the way.
static float face_effective_blink(float blink01) {
  const float base = g_style.lid_base;
  if (base >= 0.99f) return 1.0f;
  return base + (1.0f - base) * blink01;
}

// Pupil overlay after atlas blit (look offset). Cheap vs rebuilding the whole eye.
static void draw_pupil_at(int cx, int cy) {
  const int pupil_r = max(3, (int)lroundf(g_style.pupil_r));
  const float lx = g_look_x;
  const float ly = g_look_y + g_style.look_y_bias;
  const int px = cx + (int)lroundf(lx);
  const int py = cy + 2 + (int)lroundf(ly);
  tft.fillCircle(px, py, pupil_r, 0x10A2);
  tft.fillCircle(px - pupil_r / 3, py - pupil_r / 3, max(2, pupil_r / 4), 0xFFFF);
}

static constexpr uint16_t COL_EYE_WHITE = 0xFFDD;  // #fff8ee
static constexpr uint16_t COL_IRIS = 0xCC29;       // #c9854a
static constexpr uint16_t COL_PUPIL = 0x3922;      // #3a2416
static constexpr uint16_t COL_SPARK_WARM = 0xFF38; // #ffe7c2
static constexpr uint16_t COL_BLUSH = 0xF556;      // #f0a8b0
static constexpr uint16_t COL_SLEEP_LINE = 0xF7FC; // #f4ffe4
static constexpr uint16_t COL_BROW = 0xF654;       // #f0c9a0
static constexpr uint16_t COL_SLEEP_BROW = 0xD775; // #d7efb0
static constexpr int EYE_RX = 32;
static constexpr int EYE_RY = 36;

static void draw_face_features(float blink01) {
  (void)blink01;
  if (g_emotion_morphing) {
    const FaceTransition tr = FACE_TRANSITIONS[face_transition_index(g_emotion_from, g_emotion_to)];
    face_show_frame(tft, tr.start);
  } else {
    face_show_emotion(g_emotion);
  }
}

static void face_show_emotion(FaceEmotion emotion) {
  face_show_frame(tft, FACE_STILL_FRAME[emotion]);
  g_face_active = true;
  g_face_last_draw_ms = millis();
}

static void draw_face(float blink01) {
  (void)blink01;
  if (g_emotion_morphing) {
    const FaceTransition tr = FACE_TRANSITIONS[face_transition_index(g_emotion_from, g_emotion_to)];
    face_show_frame(tft, tr.start);
  } else if (g_emotion == EMO_SPEAK) {
    face_show_frame(tft, FACE_SPEAK_START);
  } else {
    face_show_emotion(g_emotion);
  }
  g_face_active = true;
  Serial.printf("FACE: %s image\n", face_emotion_name(g_emotion));
}

static void face_reset_blink() {
  g_blink_phase = BLINK_WAIT;
  face_apply_style();
  g_blink_amount = (g_style.lid_base >= 0.99f) ? 1.0f : 0.0f;
  g_blink_phase_start_ms = millis();
  g_blink_phase_dur_ms = 2500 + (uint32_t)(esp_random() % 2000);
  g_look_x = g_look_y = 0.0f;
  g_look_tx = g_look_ty = 0.0f;
  g_look_drawn_x = g_look_drawn_y = 999.0f;
  g_look_retarget_ms = millis() + 800 + (uint32_t)(esp_random() % 1200);
  if (g_emotion_since_ms == 0) g_emotion_since_ms = millis();
}

// Restart idle face from the current 24h day mode (or happy if moods are off).
static void face_test_begin() {
  g_face_test = true;
  g_face_test_start_ms = millis();
  g_emotion_morphing = false;
  g_waking = false;
  g_emotion = EMO_HAPPY;
  g_emotion_from = g_emotion_to = EMO_HAPPY;
  face_show_frame(tft, FACE_STILL_FRAME[EMO_HAPPY]);
  g_face_active = true;
  Serial.println("FACE: boot test loop");
}

static void face_test_tick(uint32_t now) {
  const FaceTestView view = face_test_view(now - g_face_test_start_ms);
  if (view.transitioning) {
    const FaceTransition tr =
        FACE_TRANSITIONS[face_transition_index(view.from, view.to)];
    int frame = view.anim_frame;
    if (frame >= tr.count) frame = tr.count - 1;
    face_show_frame(tft, tr.start + frame);
    g_emotion = (FaceEmotion)view.from;
  } else if (view.blinking) {
    face_show_frame(tft, FACE_BLINK_START + view.anim_frame);
    g_emotion = EMO_HAPPY;
  } else {
    face_show_frame(tft, FACE_STILL_FRAME[view.emotion]);
    g_emotion = (FaceEmotion)view.emotion;
  }
  g_face_active = true;
}

static void face_start_idle() {
  face_test_begin();
  return;
  g_waking = false;
  g_yawn = 0.0f;
  g_emotion_morphing = false;
  g_reminder_until_ms = 0;
#if FACE_FAST_DAY && FACE_MOOD_CYCLE
  // First idle after boot starts at virtual 07:00 (morning bored), not midnight sleep.
  if (g_fast_day_epoch_ms == 0) {
    const uint32_t start_offset =
        (uint32_t)((7.0f / 24.0f) * (float)FACE_VIRTUAL_DAY_MS);
    g_fast_day_epoch_ms = millis() - start_offset;
    g_fast_hour_logged = -1;
    Serial.printf(
        "FACE FAST-DAY: ON — 5 min = 24 h, start ~07:00 (tea~%lus, nap off)\n",
        (unsigned long)(FACE_TEA_MS / 1000UL));
  }
#endif
  face_note_activity();
#if FACE_MOOD_CYCLE
  const FaceEmotion want = face_desired_emotion(millis());
  Serial.printf("FACE: idle day mode -> %s\n", face_emotion_name(want));
#else
  const FaceEmotion want = EMO_HAPPY;
  Serial.println("FACE: mood cycle OFF — stay happy");
#endif
  const FaceEmotion from = g_emotion_morphing ? g_emotion_to : g_emotion;
  g_emotion_morphing = false;
  g_waking = false;
  g_mood_check_ms = millis();
  if (g_face_active && from != want) {
    g_emotion = from;
    face_begin_morph(want);
  } else {
    g_emotion = want;
    g_emotion_from = g_emotion_to = want;
    g_emotion_since_ms = millis();
    face_show_emotion(want);
  }
}

static void face_update_look(uint32_t now) {
  // Fully closed sleep (or morphing deep into it): park gaze.
  if (g_style.lid_base >= 0.95f && !g_emotion_morphing) {
    g_look_x = g_look_y = g_look_tx = g_look_ty = 0.0f;
    return;
  }

  float look_max_x = FACE_LOOK_MAX_X;
  float look_max_y = FACE_LOOK_MAX_Y;
  // Bias roam range from current (possibly lerped) smile/pupil excitement.
  if (g_style.pupil_r > (float)FACE_PUPIL_R + 1.0f) {
    look_max_x = FACE_LOOK_MAX_X + 3.0f;
    look_max_y = FACE_LOOK_MAX_Y + 2.0f;
  } else if (g_style.lid_base > 0.25f) {
    look_max_x = FACE_LOOK_MAX_X * 0.5f;
    look_max_y = FACE_LOOK_MAX_Y * 0.4f;
  }

  if ((int32_t)(now - g_look_retarget_ms) >= 0) {
    const float rx = ((int)(esp_random() % 2001) - 1000) / 1000.0f;
    const float ry = ((int)(esp_random() % 2001) - 1000) / 1000.0f;
    g_look_tx = rx * look_max_x;
    g_look_ty = ry * look_max_y;
    g_look_retarget_ms = now + 1400 + (uint32_t)(esp_random() % 2600);
  }
  g_look_x += (g_look_tx - g_look_x) * 0.06f;
  g_look_y += (g_look_ty - g_look_y) * 0.06f;
}

static void face_tick() {
  if (g_price_showing) return;
  if (g_speak_until_ms != 0) return;
  if (g_face_test) {
    face_test_tick(millis());
    return;
  }
  if (WiFi.status() != WL_CONNECTED) return;

  const uint32_t now = millis();
  if (g_last_activity_ms == 0) face_note_activity();
  if (g_next_tea_ms == 0) g_next_tea_ms = now + FACE_TEA_MS;
  if (g_mood_check_ms == 0) g_mood_check_ms = now;

  // Play the pre-rendered transition, then hold the still image.
  if (g_emotion_morphing) {
    const FaceTransition tr = FACE_TRANSITIONS[face_transition_index(g_emotion_from, g_emotion_to)];
    const uint32_t step = tr.step_ms ? tr.step_ms : 1;
    int frame = (int)((now - g_morph_start_ms) / step);
    if (frame >= tr.count) {
      g_emotion_morphing = false;
      g_waking = false;
      g_emotion = g_emotion_to;
      g_emotion_since_ms = now;
      face_show_emotion(g_emotion);
      Serial.printf("FACE: now %s\n", face_emotion_name(g_emotion));
    } else {
      face_show_frame(tft, tr.start + frame);
    }
    return;
  }

#if FACE_MOOD_CYCLE
  // Conversation faces own the LCD until the host returns to idle.
  if (!face_in_conversation()) {
    // Tea/break reminder: chime + excited face for a few seconds.
    if (g_reminder_until_ms != 0 && (int32_t)(now - g_reminder_until_ms) >= 0) {
      g_reminder_until_ms = 0;
      g_next_tea_ms = now + FACE_TEA_MS;
      const FaceEmotion back = face_desired_emotion(now);
      if (back != g_emotion) {
        face_begin_morph(back);
        return;
      }
    } else if (g_reminder_until_ms == 0 &&
               (int32_t)(now - g_next_tea_ms) >= 0 &&
               !g_price_showing) {
      g_reminder_until_ms = now + FACE_TEA_HOLD_MS;
      g_next_tea_ms = now + FACE_TEA_MS;
      face_sfx_tea();
      Serial.println("FACE: tea/break reminder");
      if (g_emotion != EMO_EXCITED) {
        face_begin_morph(EMO_EXCITED);
        return;
      }
    }

    // 24h day-mode shifter — poll every ~20s (400ms in FAST_DAY).
    if ((now - g_mood_check_ms) >= FACE_MOOD_CHECK_MS) {
      g_mood_check_ms = now;
      if (g_reminder_until_ms == 0 ||
          (int32_t)(now - g_reminder_until_ms) >= 0) {
        const FaceEmotion want = face_desired_emotion(now);
        if (want != g_emotion) {
          Serial.printf("FACE: day shifter %s -> %s\n",
                        face_emotion_name(g_emotion),
                        face_emotion_name(want));
          face_begin_morph(want);
          return;
        }
      }
    }
  }
#endif

  if (g_emotion == EMO_SPEAK) {
    const int frame = FACE_SPEAK_START + (int)((now / 180) % FACE_SPEAK_COUNT);
    face_show_frame(tft, frame);
    return;
  }

  // Still face: draw once, then leave it. No blink or look redraw.
  if (!g_face_active) face_show_emotion(g_emotion);
  return;
}

#if 0
  const uint32_t elapsed = now - g_blink_phase_start_ms;
  face_apply_style();
  face_update_look(now);

  const bool can_blink = g_style.lid_base < 0.95f;
  if (can_blink) {
    switch (g_blink_phase) {
      case BLINK_WAIT:
        if (elapsed >= g_blink_phase_dur_ms) {
          g_blink_phase = BLINK_CLOSE;
          g_blink_phase_start_ms = now;
          g_blink_phase_dur_ms = 220 + (uint32_t)(esp_random() % 61);
        }
        break;
      case BLINK_CLOSE: {
        const uint32_t dur = g_blink_phase_dur_ms ? g_blink_phase_dur_ms : 1;
        g_blink_amount = ease_smoothstep((float)elapsed / (float)dur);
        if (elapsed >= g_blink_phase_dur_ms) {
          g_blink_amount = 1.0f;
          g_blink_phase = BLINK_HOLD;
          g_blink_phase_start_ms = now;
          g_blink_phase_dur_ms = 40 + (uint32_t)(esp_random() % 41);
        }
        break;
      }
      case BLINK_HOLD:
        g_blink_amount = 1.0f;
        if (elapsed >= g_blink_phase_dur_ms) {
          g_blink_phase = BLINK_OPEN;
          g_blink_phase_start_ms = now;
          g_blink_phase_dur_ms = 220 + (uint32_t)(esp_random() % 61);
        }
        break;
      case BLINK_OPEN: {
        const uint32_t dur = g_blink_phase_dur_ms ? g_blink_phase_dur_ms : 1;
        g_blink_amount = 1.0f - ease_smoothstep((float)elapsed / (float)dur);
        if (elapsed >= g_blink_phase_dur_ms) {
          g_blink_amount = 0.0f;
          g_blink_phase = BLINK_WAIT;
          g_blink_phase_start_ms = now;
          g_blink_phase_dur_ms = 3000 + (uint32_t)(esp_random() % 4001);
        }
        break;
      }
    }
  } else {
    g_blink_amount = 1.0f;
    g_blink_phase = BLINK_WAIT;
  }

  if (!g_face_active) {
    face_reset_blink();
    g_emotion_since_ms = now;
    draw_face(g_blink_amount);
    return;
  }

  const bool due = (now - g_face_last_draw_ms) >= 40;
  if (due) draw_face_features(g_blink_amount);
}
#endif

static void draw_idle_or_price() {
  if (g_price_showing) {
    if (g_price_until_ms != 0 && (int32_t)(millis() - g_price_until_ms) >= 0) {
      g_price_showing = false;
    } else {
      draw_price(g_price_title, g_price_value);
      return;
    }
  }
  if (WiFi.status() == WL_CONNECTED) {
    face_start_idle();
  }
}

// Fixed gain only — peak-normalize turned sparse spikes + noise into "voice-shaped static".
static void gain_pcm(int16_t* buf, int n, int mul = 2) {
  int peak = 1;
  for (int i = 0; i < n; ++i) {
    int a = buf[i] < 0 ? -buf[i] : buf[i];
    if (a > peak) peak = a;
  }
  Serial.printf("PCM peak=%d gain=%d\n", peak, mul);
  for (int i = 0; i < n; ++i) {
    buf[i] = sat_i16((int32_t)buf[i] * mul);
  }
}

static bool alloc_pcm_buffer() {
  if (g_pcm) {
    free(g_pcm);
    g_pcm = nullptr;
  }
  const int want = (SAMPLE_RATE * ECHO_MS) / 1000;
  const uint32_t largest = heap_caps_get_largest_free_block(MALLOC_CAP_8BIT);
  const uint32_t reserve = 24576;
  int cap = (largest > reserve) ? (int)((largest - reserve) / sizeof(int16_t)) : 0;
  if (cap > want) cap = want;
  cap = (cap / MIC_BLOCK) * MIC_BLOCK;
  if (cap < (SAMPLE_RATE * 3) / 2) {
    g_pcm_cap = 0;
    return false;
  }
  while (cap >= (SAMPLE_RATE * 3) / 2) {
    g_pcm = (int16_t*)heap_caps_malloc(cap * sizeof(int16_t), MALLOC_CAP_8BIT);
    if (g_pcm) break;
    cap -= SAMPLE_RATE / 2;
    cap = (cap / MIC_BLOCK) * MIC_BLOCK;
  }
  if (!g_pcm) {
    g_pcm_cap = 0;
    return false;
  }
  g_pcm_cap = cap;
  return true;
}

static void send_wav() {
  if (!g_pcm || g_pcm_count <= 0) {
    g_http.send(404, "text/plain", "no recording — touch the pad first");
    return;
  }
  const uint32_t data_bytes = (uint32_t)g_pcm_count * sizeof(int16_t);
  const uint32_t file_bytes = 44 + data_bytes;
  uint8_t hdr[44];
  auto le16 = [&](int off, uint16_t v) {
    hdr[off] = (uint8_t)(v & 0xff);
    hdr[off + 1] = (uint8_t)(v >> 8);
  };
  auto le32 = [&](int off, uint32_t v) {
    hdr[off] = (uint8_t)(v & 0xff);
    hdr[off + 1] = (uint8_t)((v >> 8) & 0xff);
    hdr[off + 2] = (uint8_t)((v >> 16) & 0xff);
    hdr[off + 3] = (uint8_t)((v >> 24) & 0xff);
  };
  memcpy(hdr, "RIFF", 4);
  le32(4, file_bytes - 8);
  memcpy(hdr + 8, "WAVEfmt ", 8);
  le32(16, 16);
  le16(20, 1);
  le16(22, 1);
  le32(24, SAMPLE_RATE);
  le32(28, SAMPLE_RATE * 2);
  le16(32, 2);
  le16(34, 16);
  memcpy(hdr + 36, "data", 4);
  le32(40, data_bytes);

  WiFiClient client = g_http.client();
  client.printf(
      "HTTP/1.1 200 OK\r\nContent-Type: audio/wav\r\n"
      "Content-Length: %u\r\nConnection: close\r\n\r\n",
      (unsigned)file_bytes);
  client.write(hdr, 44);
  const uint8_t* p = (const uint8_t*)g_pcm;
  uint32_t left = data_bytes;
  while (left > 0 && client.connected()) {
    size_t chunk = left > 1024 ? 1024 : left;
    size_t n = client.write(p, chunk);
    if (n == 0) break;
    p += n;
    left -= n;
    yield();
  }
}

static void http_begin() {
  g_http.on("/", []() {
    String ip = WiFi.localIP().toString();
    String html = "<html><body style='font-family:sans-serif'><h1>Robot mic</h1>";
    if (g_wav_ready && g_pcm_count > 0) {
      html += "<p><a href='/rec.wav'>Download WAV</a></p>";
      html += "<audio controls src='/rec.wav'></audio>";
    } else {
      html += "<p>Touch the pad, speak, then refresh.</p>";
    }
    html += "<p>curl -o rec.wav http://" + ip + "/rec.wav</p></body></html>";
    g_http.send(200, "text/html", html);
  });
  g_http.on("/rec.wav", HTTP_GET, send_wav);
  g_http.on("/ptt", HTTP_GET, []() {
    if (g_ptt_pending) {
      g_ptt_pending = false;
      g_http.send(200, "text/plain", "1");
    } else {
      g_http.send(200, "text/plain", "0");
    }
  });
  // Host: GET /price?t=Bitcoin&v=$42922  (URL-encoded). Shows on LCD ~45s.
  g_http.on("/price", HTTP_GET, []() {
    String title = g_http.arg("t");
    String value = g_http.arg("v");
    title.trim();
    value.trim();
    if (title.length() == 0 && value.length() == 0) {
      g_http.send(400, "text/plain", "need t and/or v");
      return;
    }
    if (title.length() >= (int)sizeof(g_price_title)) {
      title = title.substring(0, (unsigned)sizeof(g_price_title) - 1);
    }
    if (value.length() >= (int)sizeof(g_price_value)) {
      value = value.substring(0, (unsigned)sizeof(g_price_value) - 1);
    }
    title.toCharArray(g_price_title, sizeof(g_price_title));
    value.toCharArray(g_price_value, sizeof(g_price_value));
    g_price_showing = true;
    g_price_until_ms = millis() + 10000;  // then back to blinking face
    face_note_activity();
    draw_price(g_price_title, g_price_value);
    g_http.send(200, "text/plain", "OK");
  });
  g_http.on("/micclk", HTTP_GET, []() {
    PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PIN_MIC_BCLK]);
    PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PIN_MIC_WS]);
    PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PIN_MIC_SD]);
    int last_b = digitalRead(PIN_MIC_BCLK);
    int last_w = digitalRead(PIN_MIC_WS);
    int last_d = digitalRead(PIN_MIC_SD);
    uint32_t bclk_edges = 0, ws_edges = 0, sd_edges = 0, loops = 0;
    const uint32_t t0 = micros();
    while (micros() - t0 < 4000) {
      const int b = digitalRead(PIN_MIC_BCLK);
      const int w = digitalRead(PIN_MIC_WS);
      const int d = digitalRead(PIN_MIC_SD);
      if (b != last_b) bclk_edges++;
      if (w != last_w) ws_edges++;
      if (d != last_d) sd_edges++;
      last_b = b;
      last_w = w;
      last_d = d;
      loops++;
    }
    char line[160];
    snprintf(line, sizeof(line), "loops=%lu bclk_edges=%lu ws_edges=%lu sd_edges=%lu\n",
             (unsigned long)loops, (unsigned long)bclk_edges,
             (unsigned long)ws_edges, (unsigned long)sd_edges);
    g_http.send(200, "text/plain", line);
  });
  g_http.on("/micframe", HTTP_GET, []() {
    PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PIN_MIC_BCLK]);
    PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PIN_MIC_WS]);
    PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PIN_MIC_SD]);

    const uint32_t bmask = 1u << PIN_MIC_BCLK;
    const uint32_t wmask = 1u << PIN_MIC_WS;
    const bool sd_high_bank = PIN_MIC_SD >= 32;
    const uint32_t dmask = 1u << (sd_high_bank ? (PIN_MIC_SD - 32) : PIN_MIC_SD);

    uint32_t slots = 0;
    uint32_t loops = 0;
    uint32_t slot_edges_min = 0xffffffffu;
    uint32_t slot_edges_max = 0;
    uint32_t slot_rise_min = 0xffffffffu;
    uint32_t slot_rise_max = 0;
    uint32_t sd_edges_low = 0;
    uint32_t sd_edges_high = 0;
    uint32_t sd_high_low = 0;
    uint32_t sd_high_high = 0;
    uint32_t samples_low = 0;
    uint32_t samples_high = 0;
    char left_bits[40];
    char right_bits[40];
    int left_n = 0;
    int right_n = 0;
    bool captured = false;

    int last_b = (GPIO.in & bmask) ? 1 : 0;
    int last_w = (GPIO.in & wmask) ? 1 : 0;
    int last_d = ((sd_high_bank ? GPIO.in1.val : GPIO.in) & dmask) ? 1 : 0;
    uint32_t slot_edges = 0;
    uint32_t slot_rise = 0;
    const uint32_t t0 = micros();
    while (slots < 80 && loops < 400000) {
      if ((loops & 63u) == 0 && micros() - t0 > 4000) break;
      const uint32_t in0 = GPIO.in;
      const uint32_t in1 = GPIO.in1.val;
      const int b = (in0 & bmask) ? 1 : 0;
      const int w = (in0 & wmask) ? 1 : 0;
      const int d = ((sd_high_bank ? in1 : in0) & dmask) ? 1 : 0;
      loops++;

      if (b != last_b) {
        slot_edges++;
        if (b == 1) {
          slot_rise++;
          if (w == 0) {
            samples_low++;
            if (d) sd_high_low++;
            if (slots > 0 && !captured && left_n < 32) left_bits[left_n++] = d ? '1' : '0';
          } else {
            samples_high++;
            if (d) sd_high_high++;
            if (slots > 0 && !captured && right_n < 32) right_bits[right_n++] = d ? '1' : '0';
          }
        }
      }
      if (d != last_d) {
        if (w == 0) sd_edges_low++;
        else sd_edges_high++;
      }
      if (w != last_w) {
        if (slots > 0) {
          if (slot_edges < slot_edges_min) slot_edges_min = slot_edges;
          if (slot_edges > slot_edges_max) slot_edges_max = slot_edges;
          if (slot_rise < slot_rise_min) slot_rise_min = slot_rise;
          if (slot_rise > slot_rise_max) slot_rise_max = slot_rise;
        }
        slots++;
        slot_edges = 0;
        slot_rise = 0;
        if (!captured && (left_n < 24 || right_n < 24)) {
          left_n = 0;
          right_n = 0;
        } else if (left_n >= 24 && right_n >= 24) {
          captured = true;
        }
      }
      last_b = b;
      last_w = w;
      last_d = d;
    }
    left_bits[left_n] = 0;
    right_bits[right_n] = 0;
    if (slot_edges_min == 0xffffffffu) slot_edges_min = 0;
    if (slot_rise_min == 0xffffffffu) slot_rise_min = 0;

    const uint32_t elapsed = micros() - t0;
    const uint32_t clkm = I2S0.clkm_conf.clkm_div_num;
    const uint32_t bck = I2S0.sample_rate_conf.rx_bck_div_num;
    const uint32_t bits = I2S0.sample_rate_conf.rx_bits_mod;
    char line[420];
    snprintf(line, sizeof(line),
             "slots=%lu loops=%lu us=%lu slot_edges=%lu..%lu slot_rise=%lu..%lu "
             "sd_edges_low=%lu sd_edges_high=%lu sd_high_low=%lu/%lu sd_high_high=%lu/%lu "
             "rx_mono=%lu rx_msb_shift=%lu rx_chan_mod=%lu bits=%lu bck_div=%lu clkm=%lu "
             "left=%s right=%s\n",
             (unsigned long)slots, (unsigned long)loops, (unsigned long)elapsed,
             (unsigned long)slot_edges_min, (unsigned long)slot_edges_max,
             (unsigned long)slot_rise_min, (unsigned long)slot_rise_max,
             (unsigned long)sd_edges_low, (unsigned long)sd_edges_high,
             (unsigned long)sd_high_low, (unsigned long)samples_low,
             (unsigned long)sd_high_high, (unsigned long)samples_high,
             (unsigned long)I2S0.conf.rx_mono, (unsigned long)I2S0.conf.rx_msb_shift,
             (unsigned long)I2S0.conf_chan.rx_chan_mod, (unsigned long)bits,
             (unsigned long)bck, (unsigned long)clkm,
             left_bits, right_bits);
    g_http.send(200, "text/plain", line);
  });
  g_http.on("/micbin", HTTP_GET, []() {
    if (!g_mic_ok) {
      g_http.send(503, "text/plain", "mic off");
      return;
    }
    const int want_words = 4000;
    static int32_t raw_words[4000];
    int got_words = 0;
    const uint32_t t0 = millis();
    while (got_words < want_words && millis() - t0 < 500) {
      int32_t block[MIC_BLOCK];
      size_t bytes_read = 0;
      if (i2s_read(I2S_NUM_0, block, sizeof(block), &bytes_read, 40 / portTICK_PERIOD_MS) != ESP_OK) {
        continue;
      }
      int n = (int)(bytes_read / sizeof(int32_t));
      if (got_words + n > want_words) n = want_words - got_words;
      memcpy(raw_words + got_words, block, (size_t)n * sizeof(int32_t));
      got_words += n;
    }
    WiFiClient client = g_http.client();
    const uint32_t nbytes = (uint32_t)got_words * sizeof(int32_t);
    client.printf(
        "HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\n"
        "Content-Length: %u\r\nConnection: close\r\n\r\n",
        (unsigned)nbytes);
    client.write((const uint8_t*)raw_words, nbytes);
  });
  g_http.on("/micraw", HTTP_GET, []() {
    if (!g_mic_ok) {
      g_http.send(503, "text/plain", "mic off");
      return;
    }
    int even_n = 0, odd_n = 0, even_zero = 0, odd_zero = 0;
    int even_raw = 0, odd_raw = 0;
    int even16 = 0, odd16 = 0, even14 = 0, odd14 = 0, even11 = 0, odd11 = 0, even8 = 0, odd8 = 0;
    int even16_clip = 0, odd16_clip = 0;
    uint32_t sample[4] = {0, 0, 0, 0};
    bool next_even = true;
    const uint32_t t0 = millis();
    while (millis() - t0 < 300) {
      int32_t block[MIC_BLOCK];
      size_t bytes_read = 0;
      if (i2s_read(I2S_NUM_0, block, sizeof(block), &bytes_read, 40 / portTICK_PERIOD_MS) != ESP_OK) {
        continue;
      }
      const int n = (int)(bytes_read / sizeof(int32_t));
      for (int i = 0; i < n; ++i) {
        const int32_t raw = block[i];
        const int mag = raw < 0 ? -raw : raw;
        const int a16 = abs((int)(int16_t)(raw >> 16));
        const int a14 = abs((int)sat_i16(raw >> 14));
        const int a11 = abs((int)sat_i16(raw >> 11));
        const int a8 = abs((int)sat_i16(raw >> 8));
        if (next_even) {
          if (even_n < 4) sample[even_n] = (uint32_t)raw;
          even_n++;
          if (raw == 0) even_zero++;
          if (mag > even_raw) even_raw = mag;
          if (a16 > even16) even16 = a16;
          if (a14 > even14) even14 = a14;
          if (a11 > even11) even11 = a11;
          if (a8 > even8) even8 = a8;
          if (a16 >= 32000) even16_clip++;
        } else {
          odd_n++;
          if (raw == 0) odd_zero++;
          if (mag > odd_raw) odd_raw = mag;
          if (a16 > odd16) odd16 = a16;
          if (a14 > odd14) odd14 = a14;
          if (a11 > odd11) odd11 = a11;
          if (a8 > odd8) odd8 = a8;
          if (a16 >= 32000) odd16_clip++;
        }
        next_even = !next_even;
      }
    }
    char line[360];
    snprintf(line, sizeof(line),
             "even_n=%d odd_n=%d even_zero=%d odd_zero=%d even_raw=%d odd_raw=%d even16=%d odd16=%d even14=%d odd14=%d even11=%d odd11=%d even8=%d odd8=%d even16_clip=%d odd16_clip=%d raw=%08lx,%08lx,%08lx,%08lx\n",
             even_n, odd_n, even_zero, odd_zero, even_raw, odd_raw,
             even16, odd16, even14, odd14, even11, odd11, even8, odd8,
             even16_clip, odd16_clip,
             (unsigned long)sample[0], (unsigned long)sample[1],
             (unsigned long)sample[2], (unsigned long)sample[3]);
    g_http.send(200, "text/plain", line);
  });
  g_http.on("/facestat", HTTP_GET, []() {
    char line[220];
    snprintf(line, sizeof(line),
             "reset=%d heap=%u fs=%d size=%u crc=%08lx shown=%d draws=%lu fails=%lu test=%d uptime=%lu\n",
             (int)esp_reset_reason(), (unsigned)ESP.getFreeHeap(),
             g_face_fs_ok ? 1 : 0,
             g_face_fs_ok ? (unsigned)g_face_file.size() : 0,
             (unsigned long)face_pack_crc(), g_face_shown,
             (unsigned long)g_face_draws, (unsigned long)g_face_fails,
             g_face_test ? 1 : 0, (unsigned long)millis());
    g_http.send(200, "text/plain", line);
  });
  // Host: GET /face?state=listen|think|speak|idle
  g_http.on("/face", HTTP_GET, []() {
    String state = g_http.arg("state");
    state.trim();
    if (!face_set_state(state.c_str())) {
      g_http.send(400, "text/plain", "state=listen|think|speak|idle");
      return;
    }
    g_http.send(200, "text/plain", "OK");
  });
  g_http.begin();
}

static bool record_pcm() {
  if (!g_mic_ok || (!g_pcm && !alloc_pcm_buffer())) return false;

  const int ms = (g_pcm_cap * 1000) / SAMPLE_RATE;
  draw_status2("LISTEN", "speak now");
  delay(40);

  g_pcm_count = 0;
  int peak = 0;
  const uint32_t t0 = millis();
  // Stereo frame: the even word is the left slot.
  auto take_sample = [&](int32_t raw) {
    int16_t s = mic_word_to_i16(raw);
    g_pcm[g_pcm_count++] = s;
    int ap = s < 0 ? -s : s;
    if (ap > peak) peak = ap;
  };

  while (g_pcm_count < g_pcm_cap && millis() - t0 < (uint32_t)(ms + 400)) {
    int32_t block[MIC_BLOCK];
    size_t bytes_read = 0;
    if (i2s_read(I2S_NUM_0, block, sizeof(block), &bytes_read, 40 / portTICK_PERIOD_MS) != ESP_OK) {
      continue;
    }
    int n = (int)(bytes_read / sizeof(int32_t));
    if (n <= 0) continue;

    for (int idx = 0; idx + 1 < n && g_pcm_count < g_pcm_cap; idx += 2) {
      take_sample(block[idx]);
    }
  }

  Serial.printf("REC n=%d peak=%d\n", g_pcm_count, peak);
  return g_pcm_count > SAMPLE_RATE / 4 && peak > 1;
}

static void play_pcm() {
  if (!g_pcm || g_pcm_count <= 0) return;
  gain_pcm(g_pcm, g_pcm_count, 2);
  g_wav_ready = true;
  draw_status("ECHO");
  delay(50);
  speaker_write_mono(g_pcm, g_pcm_count);
  int16_t z[128] = {0};
  speaker_write_mono(z, 128);
}

void setup() {
  Serial.begin(115200);
  delay(400);
  Serial.println("\nTOUCH: restored mic path + echo/wav");

  pinMode(PIN_BL, OUTPUT);
  digitalWrite(PIN_BL, HIGH);
  pinMode(PIN_TOUCH, INPUT_PULLDOWN);

  // LCD first so Wi‑Fi status can be shown while connecting.
  SPI.begin(PIN_SCK, -1, PIN_MOSI, PIN_CS);
  hw_reset();
  tft.init(240, 280, SPI_MODE3);
  tft.setSPISpeed(TFT_SPI_HZ);
  tft.setRotation(1);
  draw_status("WIFI…");

  wifi_ota_begin();
  if (WiFi.status() == WL_CONNECTED) {
    http_begin();
    g_play_server.begin();
    g_mic_server.begin();
    Serial.printf("PLAY: tcp://%s:8080\n", WiFi.localIP().toString().c_str());
    Serial.printf("MIC: tcp://%s:8081\n", WiFi.localIP().toString().c_str());
  } else {
    draw_status("WIFI?");
  }

  // Echo PCM buffer unused while touch streams the robot mic; keep helper linked.
  (void)alloc_pcm_buffer;
  Serial.printf("PLAY: stream chunks %d samples free=%u\n",
                PLAY_CHUNK_SAMPLES, (unsigned)ESP.getFreeHeap());
  g_mic_ok = mic_begin();
  g_spk_ok = speaker_begin();

  if (g_spk_ok && WiFi.status() == WL_CONNECTED) {
    // Spoken confirmation on the amp (baked PCM from macOS say).
    speaker_write_mono(WIFI_CONNECTED_PCM, WIFI_CONNECTED_PCM_LEN);
    int16_t z[128] = {0};
    speaker_write_mono(z, 128);
  } else if (g_spk_ok) {
    speaker_beep(440.0f, 120);
  }

  face_player_begin();

  // Idle UI is the still face image — never leave a sticky "WIFI connected" screen.
  if (WiFi.status() != WL_CONNECTED) {
    draw_status2("READY", "no wifi");
  } else {
    face_test_begin();
  }

  (void)g_mic_ok;
}

void loop() {
  ArduinoOTA.handle();
  g_http.handleClient();
  play_server_poll();
  mic_server_poll();
  face_tick();

  static uint32_t last_btn = 0;
  static uint32_t down_at = 0;
  static uint32_t idle_since = 0;
  static bool touch_ready = false;

  // Touch → push-to-talk: host polls /ptt, streams the robot mic, then plays here.
  // Wait until GPIO 4 has stayed idle so a boot-time HIGH cannot arm a turn.
  const bool down = digitalRead(PIN_TOUCH) == HIGH;
  if (!touch_ready) {
    if (down) {
      idle_since = 0;
    } else if (idle_since == 0) {
      idle_since = millis();
    } else if (millis() - idle_since >= 300) {
      touch_ready = true;
    }
  } else if (down && down_at == 0) {
    down_at = millis();
  } else if (!down && down_at != 0) {
    const uint32_t held = millis() - down_at;
    down_at = 0;
    if (held >= 30 && millis() - last_btn >= 400) {
      last_btn = millis();
      g_ptt_pending = true;
      // No SPEAK text screen — attentive listening face until host drives think/speak/idle.
      face_set_state("listen");
      if (g_spk_ok) {
        speaker_beep(1400.0f, 90);
      }
    }
  }

  if (g_speak_until_ms != 0 && (int32_t)(millis() - g_speak_until_ms) >= 0) {
    g_speak_until_ms = 0;
    draw_idle_or_price();
  }
  if (g_price_showing && g_price_until_ms != 0 &&
      (int32_t)(millis() - g_price_until_ms) >= 0) {
    g_price_showing = false;
    face_start_idle();
  }
}
