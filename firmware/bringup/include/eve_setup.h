#pragma once

// First-time Wi-Fi setup for the robot. No Wi-Fi name or password lives in the code.
//
// When the robot has no saved Wi-Fi, it starts its own hotspot "EVE-XXXXXX" (WPA2, with
// a random password) and shows a QR code on its screen. The phone scans the QR with the
// free Espressif "ESP SoftAP Provisioning" app. The app and the robot then agree on an
// encrypted channel (X25519 key exchange, AES-CTR) that is locked with a random
// proof-of-possession code from the same QR, and the Wi-Fi details travel only inside
// that channel. All codes are made fresh for every setup session and never stored.

#include <stdint.h>

struct EveSetupUi {
  // Page 1: the setup QR code.
  void (*show_qr)(const char* payload);
  // Page 2: the same three values in big letters, for typing by hand. A tap on the pad flips pages.
  void (*show_codes)(const char* name, const char* password, const char* pop);
  // A short status line at the bottom of both pages ("Phone joined the hotspot").
  void (*show_note)(const char* text);
  void (*show_text)(const char* line1, const char* line2);
  bool (*pad_down)();  // true while the touch pad is pressed
};

// True when the robot has Wi-Fi details saved in its flash.
bool eve_setup_is_provisioned();

// Forget the saved Wi-Fi. The next boot starts setup.
void eve_setup_wipe();

// Run setup. Does not return: it restarts the robot once the Wi-Fi is saved, or after
// the setup window has ended and someone taps the pad.
void eve_setup_run(const EveSetupUi& ui);

static constexpr uint32_t EVE_SETUP_WINDOW_MS = 5UL * 60UL * 1000UL;  // hotspot stays up 5 minutes
static constexpr uint32_t EVE_SETUP_RESET_HOLD_MS = 3000;             // at power-on, hold the pad this long to forget Wi-Fi
