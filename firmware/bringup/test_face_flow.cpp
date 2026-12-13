// Host check for the boot face-test timeline.
#include <stdio.h>
#include <stdlib.h>

#include "include/face_test_flow.h"

static int g_fails = 0;

static void expect_true(bool ok, const char* msg) {
  if (!ok) {
    fprintf(stderr, "FAIL %s\n", msg);
    ++g_fails;
  }
}

static void expect_eq(int got, int want, const char* msg) {
  if (got != want) {
    fprintf(stderr, "FAIL %s: got %d want %d\n", msg, got, want);
    ++g_fails;
  }
}

static void check_hold(uint32_t ms, int emotion, const char* label) {
  const FaceTestView view = face_test_view(ms);
  expect_eq(view.emotion, emotion, label);
  expect_true(!view.transitioning, label);
  expect_true(!view.blinking, label);
}

static void check_blink(uint32_t ms, int frame, const char* label) {
  const FaceTestView view = face_test_view(ms);
  expect_eq(view.emotion, FT_HAPPY, label);
  expect_true(!view.transitioning, label);
  expect_true(view.blinking, label);
  expect_eq(view.anim_frame, frame, label);
}

static void check_trans(uint32_t ms, int from, int to, int frame, const char* label) {
  const FaceTestView view = face_test_view(ms);
  expect_true(view.transitioning, label);
  expect_true(!view.blinking, label);
  expect_eq(view.from, from, label);
  expect_eq(view.to, to, label);
  expect_eq(view.anim_frame, frame, label);
}

int main() {
  // Smile standby holds, then blinks once at 3s.
  check_hold(0, FT_HAPPY, "boot shows smile");
  check_hold(2999, FT_HAPPY, "smile stays open before the blink");
  check_blink(3000, 0, "blink starts at 3s");
  check_blink(3080, 1, "blink advances on its stored step");
  check_hold(3400, FT_HAPPY, "smile returns after the blink");
  check_hold(4999, FT_HAPPY, "smile hold lasts 5s");

  // Each change is a stored transition of about 2s, then a 5s hold.
  check_trans(5000, FT_HAPPY, FT_BORED, 0, "smile to bored starts");
  check_trans(5100, FT_HAPPY, FT_BORED, 1, "smile to bored advances");
  check_trans(6999, FT_HAPPY, FT_BORED, 19, "smile to bored lasts about 2s");
  check_hold(7000, FT_BORED, "bored hold starts");
  check_hold(11999, FT_BORED, "bored hold lasts 5s");

  check_trans(12000, FT_BORED, FT_SLEEP, 0, "bored to sleep starts");
  check_hold(14000, FT_SLEEP, "sleep hold starts");
  check_hold(18999, FT_SLEEP, "sleep hold lasts 5s");

  check_trans(19000, FT_SLEEP, FT_HAPPY, 0, "sleep to smile starts");
  check_hold(21000, FT_HAPPY, "second smile hold starts");
  check_blink(24000, 0, "second smile still blinks at 3s");
  check_hold(25999, FT_HAPPY, "second smile hold lasts 5s");

  check_trans(26000, FT_HAPPY, FT_THINK, 0, "smile to thinking starts");
  check_hold(28000, FT_THINK, "thinking hold starts");
  check_hold(32999, FT_THINK, "thinking hold lasts 5s");

  check_trans(33000, FT_THINK, FT_EXCITED, 0, "thinking to excited starts");
  check_hold(35000, FT_EXCITED, "excited hold starts");
  check_hold(39999, FT_EXCITED, "excited hold lasts 5s");

  check_trans(40000, FT_EXCITED, FT_HAPPY, 0, "excited to smile starts");
  check_hold(42000, FT_HAPPY, "loop returns to smile standby");
  check_blink(45000, 0, "looped smile blinks again at 3s");

  if (g_fails) {
    fprintf(stderr, "%d face-flow checks failed\n", g_fails);
    return 1;
  }
  printf("face flow checks passed\n");
  return 0;
}
