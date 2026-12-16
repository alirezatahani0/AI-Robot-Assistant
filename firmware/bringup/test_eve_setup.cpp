// Host check for the Wi-Fi setup helpers.
// Build and run:
//   g++ -std=c++17 -Wall -Ifirmware/bringup/include firmware/bringup/test_eve_setup.cpp -o /tmp/test_eve_setup && /tmp/test_eve_setup
#include <stdio.h>
#include <string.h>

#include "eve_setup_codes.h"

static int g_fails = 0;

static void expect_true(bool ok, const char* msg) {
  if (!ok) {
    printf("FAIL: %s\n", msg);
    g_fails++;
  }
}

static uint32_t g_seq = 0;
static uint32_t fake_rnd() { return g_seq++; }
static uint32_t max_rnd() { return 0xFFFFFFFFu; }

int main() {
  // Codes use only the safe alphabet and have the asked length.
  char code[16];
  g_seq = 0;
  eve_gen_code(code, 10, fake_rnd);
  expect_true(strlen(code) == 10, "code has 10 chars");
  expect_true(strspn(code, EVE_CODE_ALPHABET) == 10, "code uses only the alphabet");
  expect_true(strpbrk(code, "0O1ILDQ2Z5S6G8BUV") == nullptr, "no look-alike characters");
  eve_gen_code(code, 10, max_rnd);
  expect_true(strspn(code, EVE_CODE_ALPHABET) == 10, "max random value stays inside the alphabet");

  // Different random input gives different codes.
  char a[16], b[16];
  g_seq = 0;
  eve_gen_code(a, 10, fake_rnd);
  eve_gen_code(b, 10, fake_rnd);
  expect_true(strcmp(a, b) != 0, "consecutive codes differ");

  // Hotspot name.
  const uint8_t mac[6] = {0x24, 0x6F, 0x28, 0xA1, 0xB2, 0xC3};
  char name[16];
  eve_setup_name(name, sizeof(name), mac);
  expect_true(strcmp(name, "EVE-A1B2C3") == 0, "setup name from MAC tail");

  // QR payload.
  char qr[200];
  const int n = eve_build_setup_qr(qr, sizeof(qr), "EVE-A1B2C3", "K7M4PH9X", "H4T7WN3Y");
  expect_true(n > 0 && (size_t)n == strlen(qr), "qr length matches");
  expect_true(strstr(qr, "\"transport\":\"softap\"") != nullptr, "qr says softap");
  expect_true(strstr(qr, "\"security\":1") != nullptr, "qr asks for security 1");
  expect_true(strstr(qr, "\"pop\":\"H4T7WN3Y\"") != nullptr, "qr carries the pop");
  expect_true(strstr(qr, "\"password\":\"K7M4PH9X\"") != nullptr, "qr carries the hotspot password");
  expect_true(strstr(qr, "\"name\":\"EVE-A1B2C3\"") != nullptr, "qr carries the name");
  expect_true(eve_build_setup_qr(qr, 20, "EVE-A1B2C3", "K7M4PH9X", "H4T7WN3Y") == -1, "too small buffer fails");
  expect_true(eve_build_setup_qr(qr, sizeof(qr), "EVE\"X", "K7M4PH9X", "H4T7WN3Y") == -1, "quote in name fails");
  expect_true(eve_build_setup_qr(qr, sizeof(qr), "EVE-A1B2C3", "", "H4T7WN3Y") == -1, "empty password fails");
  expect_true(eve_build_setup_qr(qr, sizeof(qr), "EVE-A1B2C3", "K7M4PH9X", nullptr) == -1, "null pop fails");

  // Hold detector.
  EveHold h;
  expect_true(!eve_hold_update(&h, true, 1000, 10000), "press just started");
  expect_true(!eve_hold_update(&h, true, 5000, 10000), "held 4 s is not enough");
  expect_true(eve_hold_update(&h, true, 11000, 10000), "held 10 s fires");
  expect_true(!eve_hold_update(&h, true, 12000, 10000), "fires only once per press");
  expect_true(!eve_hold_update(&h, false, 12500, 10000), "release does not fire");
  expect_true(!eve_hold_update(&h, true, 13000, 10000), "new press starts again");
  expect_true(!eve_hold_update(&h, true, 20000, 10000), "7 s into the new press is not enough");
  expect_true(eve_hold_update(&h, true, 23000, 10000), "second long press fires");

  // A short tap, a break, and another tap never add up.
  EveHold t;
  eve_hold_update(&t, true, 0, 10000);
  eve_hold_update(&t, false, 6000, 10000);
  eve_hold_update(&t, true, 6100, 10000);
  expect_true(!eve_hold_update(&t, true, 12000, 10000), "a break resets the hold");

  // Millisecond counter wrap-around.
  EveHold w;
  eve_hold_update(&w, true, 0xFFFFFFF0u, 100);
  expect_true(eve_hold_update(&w, true, 0x00000080u, 100), "hold works across millis wrap");

  if (g_fails == 0) printf("ok\n");
  return g_fails == 0 ? 0 : 1;
}
