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

// Characters that have a meaning inside a Wi-Fi QR code and would need escaping.
static inline bool eve_qr_field_safe(const char* s) {
  if (!s || !*s) return false;
  for (; *s; s++) {
    if (strchr("\\;,:\"", *s) || (unsigned char)*s < 0x20) return false;
  }
  return true;
}

// The standard Wi-Fi QR code ("WIFI:T:WPA;S:name;P:password;;"). The iPhone and Android
// cameras read it and offer to join the hotspot. Returns the length, or -1 if a field is
// empty, has special characters, or does not fit.
inline int eve_build_wifi_qr(char* out, size_t cap, const char* name, const char* password) {
  if (!eve_qr_field_safe(name) || !eve_qr_field_safe(password)) return -1;
  const int n = snprintf(out, cap, "WIFI:T:WPA;S:%s;P:%s;;", name, password);
  if (n < 0 || (size_t)n >= cap) return -1;
  return n;
}

// Wi-Fi details from the setup page: a network name of 1 to 32 bytes, and either no
// password (open network) or one of 8 to 63 characters (WPA).
inline bool eve_wifi_credentials_ok(const char* ssid, const char* pass) {
  if (!ssid || !pass) return false;
  const size_t s = strlen(ssid);
  const size_t p = strlen(pass);
  if (s < 1 || s > 32) return false;
  return p == 0 || (p >= 8 && p <= 63);
}

// Copies `in` into out with the characters that matter in HTML turned into entities.
// Returns false when out is too small (out is then still NUL terminated).
inline bool eve_html_escape(char* out, size_t cap, const char* in) {
  if (cap == 0) return false;
  size_t o = 0;
  for (; in && *in; in++) {
    const char* rep = nullptr;
    switch (*in) {
      case '&': rep = "&amp;"; break;
      case '<': rep = "&lt;"; break;
      case '>': rep = "&gt;"; break;
      case '"': rep = "&quot;"; break;
      case '\'': rep = "&#39;"; break;
      default: break;
    }
    const size_t need = rep ? strlen(rep) : 1;
    if (o + need >= cap) {
      out[o] = '\0';
      return false;
    }
    if (rep) {
      memcpy(out + o, rep, need);
    } else {
      out[o] = *in;
    }
    o += need;
  }
  out[o] = '\0';
  return true;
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
