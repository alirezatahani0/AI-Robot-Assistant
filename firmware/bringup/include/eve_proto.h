#pragma once

// Messages between the robot and the Eve server. No Arduino code in here, so
// test_eve_proto.cpp can check it on the computer.

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum EveMsgType : uint8_t {
  EVE_UNKNOWN = 0,
  EVE_HELLO_OK,
  EVE_FACE,
  EVE_MIC,
  EVE_PLAY_BEGIN,
  EVE_PLAY_END,
  EVE_LANG,
};

struct EveMsg {
  EveMsgType type;
  char state[12];
  char lang[4];  // two letters, for example "en" or "fa"
  bool on;
  uint32_t bytes;
};

// Binary frame type bytes.
static constexpr uint8_t EVE_FRAME_MIC = 1;   // robot -> server, int16 LE PCM @ 16 kHz
static constexpr uint8_t EVE_FRAME_PLAY = 2;  // server -> robot, int16 LE PCM @ 16 kHz

static inline const char* eve_skip_space(const char* p) {
  while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') ++p;
  return p;
}

// Returns a pointer to the value after `"key":` or nullptr. A quoted word that
// is a value (not followed by a colon) is not mistaken for a key.
static inline const char* eve_find_value(const char* json, const char* key) {
  char pattern[24];
  const int n = snprintf(pattern, sizeof(pattern), "\"%s\"", key);
  if (n <= 0 || (size_t)n >= sizeof(pattern)) return nullptr;
  const char* from = json;
  while ((from = strstr(from, pattern)) != nullptr) {
    const char* after = eve_skip_space(from + n);
    if (*after == ':') return eve_skip_space(after + 1);
    from += n;
  }
  return nullptr;
}

static inline bool eve_json_str(const char* json, const char* key, char* out, size_t cap) {
  const char* v = eve_find_value(json, key);
  if (!v || *v != '"') return false;
  ++v;
  size_t len = 0;
  while (v[len] != '"' && v[len] != '\0') ++len;
  if (v[len] != '"' || len + 1 > cap) return false;
  memcpy(out, v, len);
  out[len] = '\0';
  return true;
}

static inline bool eve_json_bool(const char* json, const char* key, bool* out) {
  const char* v = eve_find_value(json, key);
  if (!v) return false;
  if (strncmp(v, "true", 4) == 0) {
    *out = true;
    return true;
  }
  if (strncmp(v, "false", 5) == 0) {
    *out = false;
    return true;
  }
  return false;
}

static inline bool eve_json_uint(const char* json, const char* key, uint32_t* out) {
  const char* v = eve_find_value(json, key);
  if (!v || *v < '0' || *v > '9') return false;
  uint64_t value = 0;
  int digits = 0;
  while (*v >= '0' && *v <= '9') {
    value = value * 10 + (uint64_t)(*v - '0');
    if (++digits > 10 || value > 0xFFFFFFFFull) return false;
    ++v;
  }
  *out = (uint32_t)value;
  return true;
}

static inline bool eve_put_escaped(char* out, size_t cap, size_t* pos, const char* text) {
  for (const char* p = text; *p; ++p) {
    const bool escape = (*p == '"' || *p == '\\');
    if (*pos + (escape ? 2 : 1) >= cap) return false;
    if (escape) out[(*pos)++] = '\\';
    out[(*pos)++] = *p;
  }
  return true;
}

// Builds the first message. Returns its length, or -1 when it does not fit.
static inline int eve_build_hello(char* out, size_t cap, const char* id, const char* fw, const char* ip,
                                  const char* token) {
  size_t pos = 0;
  auto put_raw = [&](const char* text) {
    const size_t n = strlen(text);
    if (pos + n >= cap) return false;
    memcpy(out + pos, text, n);
    pos += n;
    return true;
  };
  auto put_field = [&](const char* name, const char* value) {
    return put_raw(name) && eve_put_escaped(out, cap, &pos, value) && put_raw("\"");
  };
  if (!put_raw("{\"t\":\"hello\"")) return -1;
  if (!put_field(",\"id\":\"", id)) return -1;
  if (!put_field(",\"fw\":\"", fw)) return -1;
  if (!put_field(",\"ip\":\"", ip)) return -1;
  if (!put_field(",\"token\":\"", token)) return -1;
  if (!put_raw("}")) return -1;
  out[pos] = '\0';
  return (int)pos;
}

// Parses one server text frame. Returns false for text that is not a message.
// A well-formed message with a type we do not know comes back as EVE_UNKNOWN.
static inline bool eve_parse_text(const char* json, EveMsg* out) {
  if (!json || !out) return false;
  memset(out, 0, sizeof(*out));
  const char* start = eve_skip_space(json);
  if (*start != '{') return false;

  char type[16];
  if (!eve_json_str(json, "t", type, sizeof(type))) return false;

  if (strcmp(type, "hello_ok") == 0) {
    out->type = EVE_HELLO_OK;
    return true;
  }
  if (strcmp(type, "face") == 0) {
    if (!eve_json_str(json, "state", out->state, sizeof(out->state))) return false;
    out->type = EVE_FACE;
    return true;
  }
  if (strcmp(type, "mic") == 0) {
    if (!eve_json_bool(json, "on", &out->on)) return false;
    out->type = EVE_MIC;
    return true;
  }
  if (strcmp(type, "play_begin") == 0) {
    if (!eve_json_uint(json, "bytes", &out->bytes)) return false;
    out->type = EVE_PLAY_BEGIN;
    return true;
  }
  if (strcmp(type, "play_end") == 0) {
    out->type = EVE_PLAY_END;
    return true;
  }
  if (strcmp(type, "lang") == 0) {
    if (!eve_json_str(json, "v", out->lang, sizeof(out->lang)) || strlen(out->lang) != 2) return false;
    out->type = EVE_LANG;
    return true;
  }
  out->type = EVE_UNKNOWN;
  return true;
}

// The server answers "EVE?" with "EVE! <port>".
static inline bool eve_parse_discovery_reply(const char* text, uint16_t* port) {
  if (!text || strncmp(text, "EVE! ", 5) != 0) return false;
  const char* p = text + 5;
  if (*p < '0' || *p > '9') return false;
  uint32_t value = 0;
  while (*p >= '0' && *p <= '9') {
    value = value * 10 + (uint32_t)(*p - '0');
    if (value > 65535) return false;
    ++p;
  }
  if (*p != '\0' && *p != '\n' && *p != '\r' && *p != ' ') return false;
  if (value == 0) return false;
  *port = (uint16_t)value;
  return true;
}
