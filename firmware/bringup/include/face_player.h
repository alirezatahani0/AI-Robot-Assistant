// Plays pre-rendered face images from SPIFFS. No shape drawing.
#pragma once

#include <Arduino.h>
#include <FS.h>
#include <SPIFFS.h>
#include <Adafruit_ST7789.h>
#include "face_images.h"

static File g_face_file;
static bool g_face_fs_ok = false;
static int g_face_shown = -1;
static uint32_t g_face_draws = 0;
static uint32_t g_face_fails = 0;
static uint16_t g_face_row[FACE_IMAGE_W];

static bool face_player_begin() {
  g_face_fs_ok = SPIFFS.begin(false);
  if (!g_face_fs_ok) {
    Serial.println("FACE: SPIFFS mount failed");
    return false;
  }
  g_face_file = SPIFFS.open("/faces.bin", "r");
  if (!g_face_file) {
    g_face_fs_ok = false;
    Serial.println("FACE: /faces.bin missing");
    return false;
  }
  Serial.printf("FACE: images ready, %u bytes\n", (unsigned)g_face_file.size());
  return true;
}

static bool face_show_frame(Adafruit_ST7789& tft, int index) {
  if (!g_face_fs_ok || index < 0 || index >= FACE_FRAME_COUNT) {
    g_face_fails++;
    return false;
  }
  if (index == g_face_shown) return true;
  g_face_draws++;

  const uint32_t offset = FACE_FRAME_OFFSET[index];
  if (!g_face_file.seek(offset)) {
    g_face_fails++;
    return false;
  }
  uint8_t len_bytes[2];
  if (g_face_file.read(len_bytes, 2) != 2) {
    g_face_fails++;
    return false;
  }
  const uint16_t packed = (uint16_t)len_bytes[0] | ((uint16_t)len_bytes[1] << 8);
  static uint8_t packed_buf[4096];
  if (packed == 0 || packed > sizeof(packed_buf)) {
    g_face_fails++;
    return false;
  }
  if (g_face_file.read(packed_buf, packed) != packed) {
    g_face_fails++;
    return false;
  }

  int out = 0;
  int row_fill = 0;
  tft.startWrite();
  tft.setAddrWindow(0, 0, FACE_IMAGE_W, FACE_IMAGE_H);
  for (uint16_t i = 0; i + 3 < packed && out < FACE_IMAGE_PIXELS; i += 4) {
    const uint16_t run = (uint16_t)packed_buf[i] | ((uint16_t)packed_buf[i + 1] << 8);
    const uint16_t color = (uint16_t)packed_buf[i + 2] | ((uint16_t)packed_buf[i + 3] << 8);
    for (uint16_t n = 0; n < run && out < FACE_IMAGE_PIXELS; ++n) {
      g_face_row[row_fill++] = color;
      ++out;
      if (row_fill == FACE_IMAGE_W) {
        tft.writePixels(g_face_row, FACE_IMAGE_W);
        row_fill = 0;
      }
    }
  }
  tft.endWrite();
  if (out != FACE_IMAGE_PIXELS || row_fill != 0) {
    g_face_fails++;
    g_face_shown = -1;
    return false;
  }
  g_face_shown = index;
  return true;
}

static uint32_t face_pack_crc() {
  if (!g_face_fs_ok) return 0;
  const uint32_t size = g_face_file.size();
  if (!g_face_file.seek(0)) return 0;
  uint32_t crc = 0xffffffffu;
  uint8_t buf[256];
  uint32_t left = size;
  while (left > 0) {
    const size_t want = left > sizeof(buf) ? sizeof(buf) : left;
    const int got = g_face_file.read(buf, want);
    if (got <= 0) break;
    for (int i = 0; i < got; ++i) {
      crc ^= buf[i];
      for (int b = 0; b < 8; ++b) {
        const uint32_t mask = -(crc & 1u);
        crc = (crc >> 1) ^ (0xedb88320u & mask);
      }
    }
    left -= (uint32_t)got;
  }
  g_face_file.seek(0);
  return crc ^ 0xffffffffu;
}

static int face_transition_index(int from, int to) {
  return from * FACE_STILL_COUNT + to;
}
