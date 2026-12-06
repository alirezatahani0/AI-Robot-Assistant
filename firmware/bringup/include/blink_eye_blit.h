// Full-eye pre-rendered blink blit for idle face (production path).
// Atlas: blink_eye_frames.h — open→closed RGB565, no pupil.
#pragma once

#include <Arduino.h>
#include <Adafruit_ST7789.h>
#include "blink_eye_frames.h"

// Map blink amount 0..1 → atlas index (amount should already be eased by caller).
static inline int blink_eye_frame_index(float blink01) {
  if (blink01 <= 0.0f) return 0;
  if (blink01 >= 1.0f) return BLINK_EYE_FRAMES - 1;
  return (int)lroundf(blink01 * (float)(BLINK_EYE_FRAMES - 1));
}

// Bulk-blit one eye sprite at screen top-left (x, y).
static void blink_eye_blit_frame(Adafruit_ST7789& tft, int x, int y, int frame_idx) {
  if (frame_idx < 0) frame_idx = 0;
  if (frame_idx >= BLINK_EYE_FRAMES) frame_idx = BLINK_EYE_FRAMES - 1;

  static uint16_t scratch[BLINK_EYE_PIXELS];
  memcpy_P(scratch, BLINK_EYE_ATLAS[frame_idx], sizeof(scratch));

  tft.startWrite();
  tft.setAddrWindow(x, y, BLINK_EYE_W, BLINK_EYE_H);
  tft.writePixels(scratch, BLINK_EYE_PIXELS);
  tft.endWrite();
}
