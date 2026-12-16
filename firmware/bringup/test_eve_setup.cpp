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

  // Wi-Fi QR payload.
  char qr[100];
  const int n = eve_build_wifi_qr(qr, sizeof(qr), "EVE-A1B2C3", "K7M4PH9XRT");
  expect_true(n > 0 && (size_t)n == strlen(qr), "qr length matches");
  expect_true(strcmp(qr, "WIFI:T:WPA;S:EVE-A1B2C3;P:K7M4PH9XRT;;") == 0, "qr is the standard wifi format");
  expect_true(eve_build_wifi_qr(qr, 10, "EVE-A1B2C3", "K7M4PH9XRT") == -1, "too small buffer fails");
  expect_true(eve_build_wifi_qr(qr, sizeof(qr), "EVE;X", "K7M4PH9XRT") == -1, "semicolon in name fails");
  expect_true(eve_build_wifi_qr(qr, sizeof(qr), "EVE-A1B2C3", "") == -1, "empty password fails");
  expect_true(eve_build_wifi_qr(qr, sizeof(qr), "EVE-A1B2C3", nullptr) == -1, "null password fails");

  // Credentials from the setup page.
  expect_true(eve_wifi_credentials_ok("Home", "password1"), "normal wifi is fine");
  expect_true(eve_wifi_credentials_ok("Cafe", ""), "open network is fine");
  expect_true(!eve_wifi_credentials_ok("", "password1"), "empty name fails");
  expect_true(!eve_wifi_credentials_ok("Home", "short"), "7 char password fails");
  expect_true(!eve_wifi_credentials_ok("Home", "1234567"), "7 digit password fails");
  expect_true(eve_wifi_credentials_ok("Home", "12345678"), "8 char password is fine");
  char long63[64];
  memset(long63, 'a', 63);
  long63[63] = '\0';
  expect_true(eve_wifi_credentials_ok("Home", long63), "63 char password is fine");
  char long64[65];
  memset(long64, 'a', 64);
  long64[64] = '\0';
  expect_true(!eve_wifi_credentials_ok("Home", long64), "64 char password fails");
  char ssid33[34];
  memset(ssid33, 'n', 33);
  ssid33[33] = '\0';
  expect_true(!eve_wifi_credentials_ok(ssid33, "password1"), "33 byte name fails");

  // HTML escaping.
  char esc[64];
  expect_true(eve_html_escape(esc, sizeof(esc), "a<b>&\"'x") && strcmp(esc, "a&lt;b&gt;&amp;&quot;&#39;x") == 0,
              "html special characters are escaped");
  expect_true(eve_html_escape(esc, sizeof(esc), "Home Wi-Fi") && strcmp(esc, "Home Wi-Fi") == 0, "plain text is unchanged");
  char tiny[6];
  expect_true(!eve_html_escape(tiny, sizeof(tiny), "<<<<") && strlen(tiny) < sizeof(tiny), "overflow is refused and terminated");
  expect_true(eve_html_escape(esc, sizeof(esc), "") && esc[0] == '\0', "empty input");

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
