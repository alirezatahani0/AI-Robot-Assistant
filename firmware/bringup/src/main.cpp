#include <Arduino.h>
#include <SPI.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ArduinoOTA.h>
#include <math.h>
#include <string.h>
#include <driver/i2s.h>
#include <esp_system.h>
#include <esp_heap_caps.h>
#include <esp_wifi.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include "secrets.h"
#include "faces_bitmaps.h"
#include "wifi_connected_pcm.h"

// Restored mic path from e4fc674 (level meter tracked speech), plus echo + WAV download.

static constexpr int PIN_SCK = 18;
static constexpr int PIN_MOSI = 23;
static constexpr int PIN_CS = 5;
static constexpr int PIN_DC = 2;
static constexpr int PIN_RST = 17;
static constexpr int PIN_BL = 32;

// INMP441: BCLK 26, WS 25, SD 34, L/R → GND
static constexpr int PIN_MIC_BCLK = 26;
static constexpr int PIN_MIC_WS = 25;
static constexpr int PIN_MIC_SD = 34;

// MAX98357A
static constexpr int PIN_SPK_BCLK = 27;
static constexpr int PIN_SPK_LRC = 14;
static constexpr int PIN_SPK_DIN = 22;
static constexpr int PIN_SPK_SD = 13;

static constexpr int W = 280;
static constexpr int H = 240;
static constexpr int SAMPLE_RATE = 16000;
static constexpr int MIC_BLOCK = 256;
static constexpr int ECHO_MS = 3000;

static constexpr uint16_t COL_BG = 0x00E6;
static constexpr uint16_t COL_FACE = 0x4E5F;
static constexpr uint16_t COL_BAR = 0x07E0;
static constexpr uint16_t COL_BAR_BG = 0x2104;

Adafruit_ST7789 tft = Adafruit_ST7789(&SPI, PIN_CS, PIN_DC, PIN_RST);
static WebServer g_http(80);
static WiFiServer g_play_server(8080);  // host TTS push: PLAY + len + int16 PCM
static bool g_mic_ok = false;
static bool g_spk_ok = false;
static int16_t* g_pcm = nullptr;
static int g_pcm_cap = 0;
static int g_pcm_count = 0;
static bool g_wav_ready = false;
// Dedicated TTS RX buffer (avoid malloc/free mid-TCP — that caused Broken pipe / MEM).
// Keep ≤3s so classic ESP32 DRAM still has room after Wi‑Fi + TFT + I2S.
static constexpr uint32_t PLAY_MAX_BYTES = (uint32_t)SAMPLE_RATE * 2 * 3;  // 3s ≈ 96 KiB
static int16_t* g_play_buf = nullptr;
// Host polls GET /ptt — BOOT press arms one laptop-mic listen turn.
static volatile bool g_ptt_pending = false;
static uint32_t g_speak_until_ms = 0;

static void speaker_write_mono(const int16_t* pcm, int n);
static void draw_status(const char* msg);
static void draw_status2(const char* a, const char* b);
static bool alloc_pcm_buffer();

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
// Handshake: after header OK → "RECV\n", then body, then "OK\n", then play offline.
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
  if (!g_play_buf) {
    client.print("MEM\n");
    client.stop();
    return;
  }
  if (nbytes == 0 || nbytes > PLAY_MAX_BYTES || (nbytes & 1)) {
    client.print("ERR\n");
    client.stop();
    return;
  }

  client.print("RECV\n");
  client.flush();

  if (!read_exact(client, (uint8_t*)g_play_buf, nbytes, 20000)) {
    client.print("ERR\n");
    client.stop();
    draw_status2("READY", "BOOT=talk");
    return;
  }

  client.print("OK\n");
  client.flush();
  client.stop();
  delay(10);

  draw_status("PLAY");
  if (g_mic_ok) {
    i2s_stop(I2S_NUM_0);
  }
  i2s_zero_dma_buffer(I2S_NUM_1);

  speaker_write_mono(g_play_buf, (int)(nbytes / sizeof(int16_t)));
  int16_t z[128] = {0};
  speaker_write_mono(z, 128);

  if (g_mic_ok) {
    i2s_start(I2S_NUM_0);
  }
  draw_status2("READY", "BOOT=talk");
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

// INMP441: 24-bit left-justified in 32-bit word.
// One >>8 aligns to 24-bit; do NOT shift another 8 (that was crushing speech to ~0).
static inline int16_t mic_word_to_i16(int32_t raw) {
  return sat_i16(raw >> 8);
}

static bool mic_begin() {
  // Exact bring-up that made the level meter track speech (e4fc674).
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  cfg.sample_rate = SAMPLE_RATE;
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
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
  Serial.printf("MIC: restored e4fc674 STEREO SD=%d\n", PIN_MIC_SD);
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

static void speaker_beep(float hz, uint32_t ms) {
  const int n = (SAMPLE_RATE * (int)ms) / 1000;
  int16_t buf[256];
  float ph = 0;
  const float step = 2.0f * (float)M_PI * hz / (float)SAMPLE_RATE;
  int left = n;
  while (left > 0) {
    const int chunk = min(256, left);
    for (int i = 0; i < chunk; ++i) {
      buf[i] = (int16_t)(sinf(ph) * 9000.0f);
      ph += step;
    }
    speaker_write_mono(buf, chunk);
    left -= chunk;
  }
}

static void draw_status(const char* msg) {
  tft.fillScreen(COL_BG);
  tft.setTextWrap(false);
  tft.setTextColor(COL_FACE, COL_BG);
  tft.setTextSize(3);
  const int tw = (int)strlen(msg) * 18;
  tft.setCursor(max(0, (W - tw) / 2), H / 2 - 20);
  tft.print(msg);
}

static void draw_status2(const char* a, const char* b) {
  draw_status(a);
  tft.setTextSize(2);
  const int tw = (int)strlen(b) * 12;
  tft.setCursor(max(0, (W - tw) / 2), H / 2 + 24);
  tft.print(b);
}

static void draw_level_bar(float peak) {
  const int bar_x = 20, bar_y = H - 10, bar_w = W - 40, bar_h = 6;
  tft.fillRect(bar_x, bar_y, bar_w, bar_h, COL_BAR_BG);
  int fill = (int)(peak * 6.0f * (float)bar_w);
  if (fill < 0) fill = 0;
  if (fill > bar_w) fill = bar_w;
  if (fill > 0) tft.fillRect(bar_x, bar_y, fill, bar_h, COL_BAR);
}

// Live meter sample — same >>8 peak as e4fc674.
static float mic_peak01() {
  int32_t raw[MIC_BLOCK];
  size_t bytes_read = 0;
  if (i2s_read(I2S_NUM_0, raw, sizeof(raw), &bytes_read, 40 / portTICK_PERIOD_MS) != ESP_OK) {
    return 0;
  }
  const int n = (int)(bytes_read / sizeof(int32_t));
  int32_t peak = 0;
  for (int i = 0; i < n; ++i) {
    int32_t s = raw[i] >> 8;
    if (s < 0) s = -s;
    if (s > peak) peak = s;
  }
  return (float)peak / 8388608.0f;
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
    g_http.send(404, "text/plain", "no recording — press BOOT first");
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
      html += "<p>Press BOOT, speak, then refresh.</p>";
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
  int32_t odd_hold = 0;
  bool have_odd = false;

  // Like the working meter: for each stereo pair, keep the louder word.
  auto take_pair = [&](int32_t a, int32_t b) {
    int32_t a24 = a >> 8;
    int32_t b24 = b >> 8;
    int32_t aa = a24 < 0 ? -a24 : a24;
    int32_t bb = b24 < 0 ? -b24 : b24;
    int16_t s = mic_word_to_i16(aa >= bb ? a : b);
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

    int idx = 0;
    if (have_odd) {
      take_pair(odd_hold, block[0]);
      idx = 1;
      have_odd = false;
    }
    for (; idx + 1 < n && g_pcm_count < g_pcm_cap; idx += 2) {
      take_pair(block[idx], block[idx + 1]);
    }
    if (idx < n) {
      odd_hold = block[idx];
      have_odd = true;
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
  Serial.println("\nBOOT: restored mic path + echo/wav");

  pinMode(PIN_BL, OUTPUT);
  digitalWrite(PIN_BL, HIGH);
  pinMode(0, INPUT_PULLUP);

  // LCD first so Wi‑Fi status can be shown while connecting.
  SPI.begin(PIN_SCK, -1, PIN_MOSI, PIN_CS);
  hw_reset();
  tft.init(240, 280, SPI_MODE3);
  tft.setSPISpeed(27000000);
  tft.setRotation(1);
  draw_status("WIFI…");

  wifi_ota_begin();
  if (WiFi.status() == WL_CONNECTED) {
    http_begin();
    g_play_server.begin();
    Serial.printf("PLAY: tcp://%s:8080\n", WiFi.localIP().toString().c_str());
    draw_status2("WIFI connected", WiFi.localIP().toString().c_str());
  } else {
    draw_status("WIFI?");
  }

  // Prefer play buffer over unused echo PCM (BOOT no longer records onboard mic).
  g_play_buf = (int16_t*)heap_caps_malloc(PLAY_MAX_BYTES, MALLOC_CAP_8BIT);
  if (!g_play_buf) {
    Serial.printf("PLAY: buffer alloc failed need=%u free=%u\n",
                  (unsigned)PLAY_MAX_BYTES, (unsigned)ESP.getFreeHeap());
  } else {
    Serial.printf("PLAY: buffer ok %u bytes free=%u\n",
                  (unsigned)PLAY_MAX_BYTES, (unsigned)ESP.getFreeHeap());
  }
  const bool buf_ok = true;  // echo buffer optional; PTT uses laptop mic
  (void)alloc_pcm_buffer;    // keep symbol for echo helpers if re-enabled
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

  if (WiFi.status() != WL_CONNECTED) {
    draw_status2("READY", "no wifi");
  } else if (!buf_ok) {
    draw_status2("READY", "MEM?");
  } else {
    draw_status2("READY", "BOOT=talk");
  }
  (void)g_mic_ok;
}

void loop() {
  ArduinoOTA.handle();
  g_http.handleClient();
  play_server_poll();

  static uint32_t last_btn = 0;
  static uint32_t down_at = 0;
  static uint32_t last_meter = 0;

  // Idle: live level bar (optional mic health).
  if (g_mic_ok && digitalRead(0) == HIGH && millis() - last_meter > 80) {
    last_meter = millis();
    float peak = mic_peak01();
    draw_level_bar(peak);
  }

  // BOOT → push-to-talk: host polls /ptt, records laptop mic, agent, plays here.
  const bool down = digitalRead(0) == LOW;
  if (down && down_at == 0) down_at = millis();
  if (!down && down_at != 0) {
    const uint32_t held = millis() - down_at;
    down_at = 0;
    if (millis() - last_btn < 400) return;
    last_btn = millis();
    (void)held;

    g_ptt_pending = true;
    g_speak_until_ms = millis() + 10000;  // SPEAK screen auto-clears
    draw_status2("SPEAK", "5 seconds");
    if (g_spk_ok) {
      speaker_beep(1400.0f, 90);
    }
  }

  if (g_speak_until_ms != 0 && (int32_t)(millis() - g_speak_until_ms) >= 0) {
    g_speak_until_ms = 0;
    if (WiFi.status() == WL_CONNECTED) {
      draw_status2("READY", "BOOT=talk");
    }
  }
}
