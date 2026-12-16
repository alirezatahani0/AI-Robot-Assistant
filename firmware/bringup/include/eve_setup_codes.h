#pragma once

// Pure helpers for Wi-Fi setup. No Arduino or ESP calls, so they run on the host
// (see test_eve_setup.cpp).

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

// Characters that cannot be mixed up when read off a small screen or typed on a phone:
// no 0/O/D/Q, 1/I/L, 2/Z, 5/S, 6/G, 8/B, U/V. 20 symbols, about 4.3 bits each.
static const char EVE_CODE_ALPHABET[] = "ACEFHJKMNPRTWXY34679";
static constexpr size_t EVE_CODE_ALPHABET_LEN = sizeof(EVE_CODE_ALPHABET) - 1;

// Writes `chars` random symbols plus a NUL into out (needs chars + 1 bytes).
// rnd() must return 32 random bits, for example esp_random.
inline void eve_gen_code(char* out, size_t chars, uint32_t (*rnd)()) {
  for (size_t i = 0; i < chars; i++) {
    out[i] = EVE_CODE_ALPHABET[rnd() % EVE_CODE_ALPHABET_LEN];
  }
  out[chars] = '\0';
}

// The setup hotspot name, for example "EVE-A1B2C3", from the last three MAC bytes.
inline void eve_setup_name(char* out, size_t cap, const uint8_t mac[6]) {
  snprintf(out, cap, "EVE-%02X%02X%02X", mac[3], mac[4], mac[5]);
}

static inline bool eve_json_safe(const char* s) {
  if (!s || !*s) return false;
  for (; *s; s++) {
    if (*s == '"' || *s == '\\' || (unsigned char)*s < 0x20) return false;
  }
  return true;
}

// The text inside the QR code, in the format the Espressif "ESP SoftAP Provisioning"
// phone app reads. "security":1 matters: without it the app tries Security 2 and the
// robot (Security 1 only) refuses with "Security version mismatch". Returns the length, or -1 if a field is empty, unsafe or too long.
inline int eve_build_setup_qr(char* out, size_t cap, const char* name, const char* password,
                              const char* pop) {
  if (!eve_json_safe(name) || !eve_json_safe(password) || !eve_json_safe(pop)) return -1;
  const int n = snprintf(out, cap,
                         "{\"ver\":\"v1\",\"name\":\"%s\",\"password\":\"%s\",\"pop\":\"%s\","
                         "\"transport\":\"softap\",\"security\":1}",
                         name, password, pop);
  if (n < 0 || (size_t)n >= cap) return -1;
  return n;
}

// Press-and-hold detector. Feed it the pad state every loop. It returns true once
// per press, when the pad has been down for `need_ms` without a break.
struct EveHold {
  bool down = false;
  bool fired = false;
  uint32_t since = 0;
};

inline bool eve_hold_update(EveHold* h, bool pad_down, uint32_t now, uint32_t need_ms) {
  if (!pad_down) {
    h->down = false;
    h->fired = false;
    return false;
  }
  if (!h->down) {
    h->down = true;
    h->fired = false;
    h->since = now;
    return false;
  }
  if (!h->fired && (uint32_t)(now - h->since) >= need_ms) {
    h->fired = true;
    return true;
  }
  return false;
}
