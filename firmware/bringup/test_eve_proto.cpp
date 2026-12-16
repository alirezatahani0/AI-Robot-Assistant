// Host check for the robot <-> server message helpers.
// Build and run:
//   g++ -std=c++17 -Wall -Ifirmware/bringup/include firmware/bringup/test_eve_proto.cpp -o /tmp/test_eve_proto && /tmp/test_eve_proto
#include <stdio.h>
#include <string.h>

#include "eve_proto.h"

static int g_fails = 0;

static void expect_true(bool ok, const char* msg) {
  if (!ok) {
    fprintf(stderr, "FAIL %s\n", msg);
    ++g_fails;
  }
}

static void expect_str(const char* got, const char* want, const char* msg) {
  if (strcmp(got, want) != 0) {
    fprintf(stderr, "FAIL %s: got '%s' want '%s'\n", msg, got, want);
    ++g_fails;
  }
}

static void test_hello() {
  char buf[200];
  int n = eve_build_hello(buf, sizeof(buf), "robot-bringup", "link-1", "192.168.0.103", "s3cret");
  expect_true(n > 0, "hello builds");
  expect_true((size_t)n == strlen(buf), "hello length matches");
  expect_str(buf,
             "{\"t\":\"hello\",\"id\":\"robot-bringup\",\"fw\":\"link-1\",\"ip\":\"192.168.0.103\",\"token\":\"s3cret\"}",
             "hello json");

  char tiny[20];
  expect_true(eve_build_hello(tiny, sizeof(tiny), "robot-bringup", "link-1", "192.168.0.103", "s3cret") < 0,
              "hello that does not fit is refused");

  n = eve_build_hello(buf, sizeof(buf), "a\"b", "x", "y", "t\\k");
  expect_true(n > 0, "hello with quote and backslash builds");
  expect_true(strstr(buf, "\"id\":\"a\\\"b\"") != nullptr, "quote is escaped");
  expect_true(strstr(buf, "\"token\":\"t\\\\k\"") != nullptr, "backslash is escaped");
}

static void test_parse_messages() {
  EveMsg m;

  expect_true(eve_parse_text("{\"t\":\"hello_ok\"}", &m), "hello_ok parses");
  expect_true(m.type == EVE_HELLO_OK, "hello_ok type");

  expect_true(eve_parse_text("{\"t\":\"face\",\"state\":\"listen\"}", &m), "face parses");
  expect_true(m.type == EVE_FACE, "face type");
  expect_str(m.state, "listen", "face state");

  expect_true(eve_parse_text("{\"state\":\"idle\",\"t\":\"face\"}", &m), "face with reordered keys parses");
  expect_str(m.state, "idle", "reordered face state");

  expect_true(eve_parse_text("{\"t\":\"lang\",\"v\":\"fa\"}", &m), "lang parses");
  expect_true(m.type == EVE_LANG, "lang type");
  expect_str(m.lang, "fa", "lang code");
  expect_true(!eve_parse_text("{\"t\":\"lang\",\"v\":\"farsi\"}", &m), "lang that is not two letters is refused");
  expect_true(!eve_parse_text("{\"t\":\"lang\"}", &m), "lang without a value is refused");

  expect_true(eve_parse_text("{\"t\":\"mic\",\"on\":true}", &m), "mic on parses");
  expect_true(m.type == EVE_MIC && m.on, "mic on");
  expect_true(eve_parse_text("{\"t\":\"mic\",\"on\":false}", &m), "mic off parses");
  expect_true(m.type == EVE_MIC && !m.on, "mic off");

  expect_true(eve_parse_text("{\"t\":\"play_begin\",\"bytes\":32000}", &m), "play_begin parses");
  expect_true(m.type == EVE_PLAY_BEGIN && m.bytes == 32000, "play_begin bytes");

  expect_true(eve_parse_text("{\"t\":\"play_end\"}", &m), "play_end parses");
  expect_true(m.type == EVE_PLAY_END, "play_end type");

  expect_true(eve_parse_text("{ \"t\": \"face\", \"state\": \"speak\" }", &m), "spaces are allowed");
  expect_str(m.state, "speak", "spaced face state");
}

static void test_parse_rejects() {
  EveMsg m;
  expect_true(!eve_parse_text("", &m), "empty text is refused");
  expect_true(!eve_parse_text("{not json", &m), "garbage is refused");
  expect_true(!eve_parse_text(nullptr, &m), "null is refused");
  expect_true(!eve_parse_text("{\"t\":\"face\"}", &m), "face without a state is refused");
  expect_true(!eve_parse_text("{\"t\":\"face\",\"state\":\"waytoolongstatename\"}", &m),
              "over-long state is refused");
  expect_true(!eve_parse_text("{\"t\":\"mic\"}", &m), "mic without on is refused");
  expect_true(!eve_parse_text("{\"t\":\"play_begin\"}", &m), "play_begin without bytes is refused");
  expect_true(!eve_parse_text("{\"t\":\"play_begin\",\"bytes\":-5}", &m), "negative bytes are refused");
  expect_true(!eve_parse_text("{\"t\":\"play_begin\",\"bytes\":99999999999}", &m), "huge bytes are refused");

  expect_true(eve_parse_text("{\"t\":\"brand_new\"}", &m), "unknown type still parses");
  expect_true(m.type == EVE_UNKNOWN, "unknown type is reported as unknown");

  // A value that happens to be "t" must not be mistaken for the type key.
  expect_true(eve_parse_text("{\"state\":\"t\",\"t\":\"face\"}", &m), "value t is not the key");
  expect_true(m.type == EVE_FACE, "type found after a t value");
}

static void test_discovery_reply() {
  uint16_t port = 0;
  expect_true(eve_parse_discovery_reply("EVE! 8787", &port), "reply parses");
  expect_true(port == 8787, "reply port");
  expect_true(eve_parse_discovery_reply("EVE! 8787\n", &port), "trailing newline is fine");
  expect_true(!eve_parse_discovery_reply("EVE! 0", &port), "port 0 is refused");
  expect_true(!eve_parse_discovery_reply("EVE! 70000", &port), "port above 65535 is refused");
  expect_true(!eve_parse_discovery_reply("EVE! abc", &port), "non-number is refused");
  expect_true(!eve_parse_discovery_reply("EVE?", &port), "the question is not a reply");
  expect_true(!eve_parse_discovery_reply("", &port), "empty is refused");
  expect_true(!eve_parse_discovery_reply(nullptr, &port), "null is refused");
}

int main() {
  test_hello();
  test_parse_messages();
  test_parse_rejects();
  test_discovery_reply();
  if (g_fails) {
    fprintf(stderr, "%d check(s) failed\n", g_fails);
    return 1;
  }
  printf("eve_proto: all checks passed\n");
  return 0;
}
