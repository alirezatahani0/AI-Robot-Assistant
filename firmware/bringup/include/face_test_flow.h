// Boot face-test timeline. Playback uses stored frames; this only picks the cue.
#pragma once

#include <stdint.h>

enum FaceTestEmotion : int {
  FT_HAPPY = 0,
  FT_BORED = 1,
  FT_EXCITED = 2,
  FT_SLEEP = 3,
  FT_THINK = 6
};

struct FaceTestView {
  int emotion;
  int from;
  int to;
  bool transitioning;
  bool blinking;
  int anim_frame;
};

static constexpr uint32_t FACE_TEST_HOLD_MS = 5000;
static constexpr uint32_t FACE_TEST_STEP_MS = 7000;
static constexpr uint32_t FACE_TEST_BLINK_AT_MS = 3000;
static constexpr int FACE_TEST_BLINK_FRAMES = 5;
static constexpr uint16_t FACE_TEST_BLINK_STEP_MS = 80;
static constexpr int FACE_TEST_TRANS_FRAMES = 20;
static constexpr uint16_t FACE_TEST_TRANS_STEP_MS = 100;
static constexpr int FACE_TEST_STEPS = 6;

static inline FaceTestView face_test_view(uint32_t elapsed_ms) {
  static const int holds[FACE_TEST_STEPS] = {
      FT_HAPPY, FT_BORED, FT_SLEEP, FT_HAPPY, FT_THINK, FT_EXCITED};
  static const int nexts[FACE_TEST_STEPS] = {
      FT_BORED, FT_SLEEP, FT_HAPPY, FT_THINK, FT_EXCITED, FT_HAPPY};

  const uint32_t cycle = elapsed_ms % (FACE_TEST_STEP_MS * FACE_TEST_STEPS);
  const int step = (int)(cycle / FACE_TEST_STEP_MS);
  const uint32_t within = cycle % FACE_TEST_STEP_MS;

  FaceTestView view = {};
  view.emotion = holds[step];
  view.from = holds[step];
  view.to = nexts[step];

  if (within < FACE_TEST_HOLD_MS) {
    if (holds[step] == FT_HAPPY && within >= FACE_TEST_BLINK_AT_MS) {
      const int frame =
          (int)((within - FACE_TEST_BLINK_AT_MS) / FACE_TEST_BLINK_STEP_MS);
      if (frame < FACE_TEST_BLINK_FRAMES) {
        view.blinking = true;
        view.anim_frame = frame;
      }
    }
    return view;
  }

  view.transitioning = true;
  int frame = (int)((within - FACE_TEST_HOLD_MS) / FACE_TEST_TRANS_STEP_MS);
  if (frame >= FACE_TEST_TRANS_FRAMES) frame = FACE_TEST_TRANS_FRAMES - 1;
  view.anim_frame = frame;
  return view;
}
