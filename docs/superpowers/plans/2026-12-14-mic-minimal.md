# Minimal Mic Path Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Leave the robot with only the code required to capture INMP441 audio and stream it to the server.

**Architecture:** One I2S receive driver on the existing pins feeds the existing `MIC1` TCP stream. Diagnostic HTTP probes and their register includes are removed. The server `EspMic` path stays unchanged.

**Tech Stack:** ESP32 Arduino I2S (`driver/i2s.h`), PlatformIO Wi-Fi OTA, NestJS `EspMic`, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-14-mic-reset-design.md`

## Global Constraints

- BCLK GPIO 26, WS GPIO 25, SD GPIO 35, L/R tied to GND
- Sample rate 16000
- Stereo `I2S_CHANNEL_FMT_RIGHT_LEFT`, Philips `I2S_COMM_FORMAT_STAND_I2S`
- 32-bit samples and `I2S_BITS_PER_CHAN_32BIT`
- Even stereo word converted with `sat_i16(raw >> 16)`
- TCP mic port 8081, header `MIC1` plus little-endian uint32 rate
- Upload over Wi-Fi OTA to `192.168.0.103`, auth `robot-ota`, host IP `192.168.0.102`
- Do not commit unless the user asks
- Do not print secrets
- Do not start a spoken listen turn until the user says they are ready

## Review Focus

- A request to `/micbin` after the reset must return 404, so a leftover probe cannot keep reading I2S.
- A request to `/micraw` after the reset must return 404.
- TCP 8081 with the driver installed must start with ASCII `MIC1` and rate `16000`.
- A touch while the server is waiting must still set `/ptt` to `1`, so the listen turn can open.
- Speaker playback on TCP 8080 must still accept a `PLAY` header, so mic I2S setup does not take `I2S_NUM_1`.

---

### Task 1: Pin the reset in tests

**Files:**
- Modify: `server/tests/esp-mic.test.ts`
- Test: `server/tests/esp-mic.test.ts`

**Interfaces:**
- Consumes: firmware source at `firmware/bringup/src/main.cpp`
- Produces: failing assertions for the removed probes and the minimal driver

- [ ] **Step 1: Write the failing test**

Add this test to `server/tests/esp-mic.test.ts`:

```typescript
  it("keeps only the minimal mic driver and stream", () => {
    const firmware = readFileSync(
      join(ROOT, "..", "firmware/bringup/src/main.cpp"),
      "utf8",
    );
    expect(firmware).not.toContain("/micclk");
    expect(firmware).not.toContain("/micframe");
    expect(firmware).not.toContain("/micbin");
    expect(firmware).not.toContain("/micraw");
    expect(firmware).not.toContain("soc/i2s_struct.h");
    expect(firmware).toContain("PIN_MIC_BCLK = 26");
    expect(firmware).toContain("PIN_MIC_WS = 25");
    expect(firmware).toContain("PIN_MIC_SD = 35");
    expect(firmware).toContain("I2S_CHANNEL_FMT_RIGHT_LEFT");
    expect(firmware).toContain("I2S_COMM_FORMAT_STAND_I2S");
    expect(firmware).toContain("I2S_BITS_PER_CHAN_32BIT");
    expect(firmware).toContain("i2s_driver_install(I2S_NUM_0");
    expect(firmware).toContain("g_mic_server");
    expect(firmware).toContain("MIC1");
  });
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `cd /Users/alireza/Projects/Robot/server && npm test -- tests/esp-mic.test.ts`

Expected: FAIL because `/micclk`, `/micframe`, `/micbin`, and `/micraw` are still in `main.cpp`.

- [ ] **Step 3: Commit**

Skip the commit. The user has not asked for a commit.

---

### Task 2: Remove the diagnostic probes

**Files:**
- Modify: `firmware/bringup/src/main.cpp`

**Interfaces:**
- Consumes: current `http_begin()` handlers
- Produces: firmware with no `/micclk`, `/micframe`, `/micbin`, or `/micraw`

- [ ] **Step 1: Remove the probe includes**

Delete these three includes from `firmware/bringup/src/main.cpp`:

```cpp
#include <soc/i2s_struct.h>
#include <soc/gpio_sig_map.h>
#include <soc/gpio_struct.h>
```

- [ ] **Step 2: Remove the four handlers**

In `http_begin()`, delete the full handler bodies for `/micclk`, `/micframe`, `/micbin`, and `/micraw`. Leave `/facestat` and `/face` in place.

- [ ] **Step 3: Re-run the mic tests**

Run: `cd /Users/alireza/Projects/Robot/server && npm test -- tests/esp-mic.test.ts`

Expected: the new test still fails only if a removed probe string remains. After this task, the probe assertions pass and the driver assertions already pass on the current `mic_begin()`.

- [ ] **Step 4: Commit**

Skip the commit. The user has not asked for a commit.

---

### Task 3: Keep one minimal mic driver

**Files:**
- Modify: `firmware/bringup/src/main.cpp:423-460`

**Interfaces:**
- Consumes: `PIN_MIC_BCLK`, `PIN_MIC_WS`, `PIN_MIC_SD`, `MIC_SAMPLE_RATE`, `MIC_BLOCK`
- Produces: `mic_begin()` returning true only after one stereo 32-bit Philips receive driver is installed

- [ ] **Step 1: Replace `mic_begin()` with the minimal driver**

```cpp
static bool mic_begin() {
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
```

- [ ] **Step 2: Confirm the stream still uses the even slot**

Leave `mic_server_poll()` and `record_pcm()` on the even stereo word and `mic_word_to_i16()`. Do not add channel experiments, slot scans, or extra HTTP probes.

- [ ] **Step 3: Run the mic tests**

Run: `cd /Users/alireza/Projects/Robot/server && npm test -- tests/esp-mic.test.ts`

Expected: PASS.

- [ ] **Step 4: Commit**

Skip the commit. The user has not asked for a commit.

---

### Task 4: Upload and check the running mic path

**Files:**
- Modify: none

**Interfaces:**
- Consumes: OTA firmware from Tasks 2 and 3, robot `192.168.0.103`
- Produces: live confirmation that probes are gone and `MIC1` streams

- [ ] **Step 1: Confirm Eve is idle**

Run: `curl -sS -m 4 http://127.0.0.1:8787/api/status`

Expected: voice status is `waiting for touch`. If a listen turn is active, wait until it returns to `waiting for touch`.

- [ ] **Step 2: Build and upload over Wi-Fi**

Run:

```bash
cd /Users/alireza/Projects/Robot/firmware/bringup
pio run -e esp32dev_ota
pio run -e esp32dev_ota -t upload
```

Expected: `Result: OK`.

- [ ] **Step 3: Check HTTP and the removed probes**

Run:

```bash
curl -sS -m 4 -o /dev/null -w "%{http_code}\n" http://192.168.0.103/
curl -sS -m 4 -o /dev/null -w "%{http_code}\n" http://192.168.0.103/micbin
curl -sS -m 4 -o /dev/null -w "%{http_code}\n" http://192.168.0.103/micraw
curl -sS -m 4 http://192.168.0.103/ptt
```

Expected: `/` returns 200, `/micbin` and `/micraw` return 404, `/ptt` returns `0` or `1`.

- [ ] **Step 4: Check the mic stream header**

Run:

```bash
python3 - <<'PY'
import socket, struct
s = socket.create_connection(("192.168.0.103", 8081), 4)
s.settimeout(2)
header = b""
while len(header) < 8:
    chunk = s.recv(8 - len(header))
    if not chunk:
        break
    header += chunk
pcm = s.recv(640)
s.close()
print(header[:4], struct.unpack("<I", header[4:8])[0] if len(header) == 8 else None, "pcm", len(pcm))
PY
```

Expected: `b'MIC1'`, rate `16000`, and some PCM bytes. Report whether those PCM bytes are all zero. Do not start a spoken turn.

- [ ] **Step 5: Commit**

Skip the commit. The user has not asked for a commit.
