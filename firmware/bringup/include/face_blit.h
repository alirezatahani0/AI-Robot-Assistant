// Pre-rendered face grids. Playback only: copy a PROGMEM frame and blit it.
#pragma once

#include <Arduino.h>
#include <Adafruit_ST7789.h>
#include "face_frames.h"

static constexpr int FACE_BLIT_EYE_LX = 58;
static constexpr int FACE_BLIT_EYE_RX = 154;
static constexpr int FACE_BLIT_EYE_Y = 54;
static constexpr int FACE_BLIT_MOUTH_X = 90;
static constexpr int FACE_BLIT_MOUTH_Y = 150;
static constexpr int FACE_BLIT_BROW_X = 46;
static constexpr int FACE_BLIT_BROW_Y = 42;
static constexpr int FACE_BLIT_BLUSH_X = 36;
static constexpr int FACE_BLIT_BLUSH_Y = 130;

static constexpr int FACE_BLIT_SCRATCH =
    FACE_EYE_PIXELS > FACE_MOUTH_PIXELS
      ? (FACE_EYE_PIXELS > FACE_BROW_PIXELS
           ? (FACE_EYE_PIXELS > FACE_BLUSH_PIXELS ? FACE_EYE_PIXELS : FACE_BLUSH_PIXELS)
           : (FACE_BROW_PIXELS > FACE_BLUSH_PIXELS ? FACE_BROW_PIXELS : FACE_BLUSH_PIXELS))
      : (FACE_MOUTH_PIXELS > FACE_BROW_PIXELS
           ? (FACE_MOUTH_PIXELS > FACE_BLUSH_PIXELS ? FACE_MOUTH_PIXELS : FACE_BLUSH_PIXELS)
           : (FACE_BROW_PIXELS > FACE_BLUSH_PIXELS ? FACE_BROW_PIXELS : FACE_BLUSH_PIXELS));

static void face_blit_pixels(Adafruit_ST7789& tft, const uint16_t* src, int x, int y,
                             int w, int h) {
  static uint16_t scratch[FACE_BLIT_SCRATCH];
  const int n = w * h;
  memcpy_P(scratch, src, (size_t)n * sizeof(uint16_t));
  tft.startWrite();
  tft.setAddrWindow(x, y, w, h);
  tft.writePixels(scratch, n);
  tft.endWrite();
}

static void face_blit_cell(Adafruit_ST7789& tft, const FaceCell& cell) {
  FaceCell local;
  memcpy_P(&local, &cell, sizeof(local));
  const int left = local.left < FACE_EYE_FRAMES ? local.left : 0;
  const int right = local.right < FACE_EYE_FRAMES ? local.right : 0;
  const int mouth = local.mouth < FACE_MOUTH_FRAMES ? local.mouth : 0;
  const int brow = local.brow < FACE_BROW_FRAMES ? local.brow : 0;
  const int blush = local.blush < FACE_BLUSH_FRAMES ? local.blush : 0;
  face_blit_pixels(tft, FACE_BROW_ATLAS[brow], FACE_BLIT_BROW_X, FACE_BLIT_BROW_Y, FACE_BROW_W, FACE_BROW_H);
  face_blit_pixels(tft, FACE_EYE_ATLAS[left], FACE_BLIT_EYE_LX, FACE_BLIT_EYE_Y, FACE_EYE_W, FACE_EYE_H);
  face_blit_pixels(tft, FACE_EYE_ATLAS[right], FACE_BLIT_EYE_RX, FACE_BLIT_EYE_Y, FACE_EYE_W, FACE_EYE_H);
  face_blit_pixels(tft, FACE_BLUSH_ATLAS[blush], FACE_BLIT_BLUSH_X, FACE_BLIT_BLUSH_Y, FACE_BLUSH_W, FACE_BLUSH_H);
  face_blit_pixels(tft, FACE_MOUTH_ATLAS[mouth], FACE_BLIT_MOUTH_X, FACE_BLIT_MOUTH_Y, FACE_MOUTH_W, FACE_MOUTH_H);
}

static FaceCell face_grid_cell(const FaceCell* grid, int count, int index) {
  if (index < 0) index = 0;
  if (index >= count) index = count - 1;
  FaceCell cell;
  memcpy_P(&cell, &grid[index], sizeof(cell));
  return cell;
}

static int face_lid_frame(float blink01, bool spark) {
  if (blink01 < 0.0f) blink01 = 0.0f;
  if (blink01 > 1.0f) blink01 = 1.0f;
  const int lid = (int)lroundf(blink01 * (float)(FACE_EYE_LIDS - 1));
  return lid + (spark ? FACE_EYE_LIDS : 0);
}
