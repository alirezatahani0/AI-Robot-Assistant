#include "eve_link.h"

#include <Arduino.h>
#include <WebSocketsClient.h>
#include <WiFi.h>
#include <WiFiUdp.h>

#include "eve_proto.h"
#include "secrets.h"

#ifndef ROBOT_TOKEN
#error "Add #define ROBOT_TOKEN \"...\" to secrets.h (same value as ROBOT_TOKEN in the server .env)"
#endif

#ifndef EVE_FW
#define EVE_FW "link-1"
#endif

static constexpr uint16_t DISCOVERY_PORT = 8791;       // server listens here
static constexpr uint16_t DISCOVERY_LOCAL_PORT = 8792;  // robot listens here for the reply
static constexpr uint32_t PROBE_EVERY_MS = 2000;
static constexpr uint32_t RETRY_SAME_SERVER_MS = 5000;
static constexpr size_t MAX_MIC_SAMPLES = 1024;

static EveLinkHooks g_hooks = {};
static WebSocketsClient g_ws;
static WiFiUDP g_udp;
static bool g_udp_open = false;

static bool g_ws_started = false;   // begin() was called for some server
static bool g_hello_ok = false;     // server accepted our hello
static bool g_playing = false;      // between play_begin and play_end
static uint32_t g_last_probe = 0;
static uint32_t g_lost_at = 0;      // when the connection was lost (0 = not lost)
static String g_server_host;
static uint16_t g_server_port = 0;

static void start_ws(const String& host, uint16_t port) {
  g_server_host = host;
  g_server_port = port;
  g_ws.begin(host.c_str(), port, "/robot");
  g_ws_started = true;
  g_lost_at = 0;
  Serial.printf("LINK: connecting to %s:%u\n", host.c_str(), (unsigned)port);
}

static void send_hello() {
  char buf[256];
  const String ip = WiFi.localIP().toString();
  const int n = eve_build_hello(buf, sizeof(buf), OTA_HOSTNAME, EVE_FW, ip.c_str(), ROBOT_TOKEN);
  if (n < 0) {
    Serial.println("LINK: hello does not fit, check the token length");
    return;
  }
  g_ws.sendTXT(buf);
}

static void end_playback() {
  if (!g_playing) return;
  g_playing = false;
  if (g_hooks.play_end) g_hooks.play_end();
}

static void on_text(const char* text) {
  EveMsg msg;
  if (!eve_parse_text(text, &msg)) return;
  switch (msg.type) {
    case EVE_HELLO_OK:
      g_hello_ok = true;
      g_lost_at = 0;
      Serial.println("LINK: server said hello");
      break;
    case EVE_FACE:
      if (g_hooks.face) g_hooks.face(msg.state);
      break;
    case EVE_MIC:
      if (g_hooks.mic) g_hooks.mic(msg.on);
      break;
    case EVE_PLAY_BEGIN:
      g_playing = true;
      if (g_hooks.play_begin) g_hooks.play_begin(msg.bytes);
      break;
    case EVE_PLAY_END:
      end_playback();
      break;
    case EVE_LANG:
      if (g_hooks.lang) g_hooks.lang(msg.lang);
      break;
    default:
      break;
  }
}

static void on_event(WStype_t type, uint8_t* payload, size_t length) {
  switch (type) {
    case WStype_CONNECTED:
      send_hello();
      break;
    case WStype_DISCONNECTED: {
      // Failed reconnect attempts also land here; only a real loss resets the robot.
      const bool was_up = g_hello_ok;
      g_hello_ok = false;
      if (g_lost_at == 0) g_lost_at = millis();
      if (was_up) {
        Serial.println("LINK: connection lost");
        if (g_hooks.mic) g_hooks.mic(false);
        end_playback();
        if (g_hooks.face) g_hooks.face("idle");
        if (g_hooks.lost) g_hooks.lost();
      }
      break;
    }
    case WStype_TEXT:
      if (length > 0 && length < 256) {
        char text[256];
        memcpy(text, payload, length);
        text[length] = '\0';
        on_text(text);
      }
      break;
    case WStype_BIN:
      if (g_playing && length >= 3 && payload[0] == EVE_FRAME_PLAY && g_hooks.play_data) {
        g_hooks.play_data(payload + 1, (length - 1) & ~(size_t)1);
      }
      break;
    default:
      break;
  }
}

static void probe_for_server() {
  const uint32_t now = millis();
  if (now - g_last_probe >= PROBE_EVERY_MS) {
    g_last_probe = now;
    g_udp.beginPacket(WiFi.broadcastIP(), DISCOVERY_PORT);
    g_udp.print("EVE?");
    g_udp.endPacket();
  }
  if (g_udp.parsePacket() > 0) {
    char reply[32];
    const int n = g_udp.read(reply, sizeof(reply) - 1);
    if (n <= 0) return;
    reply[n] = '\0';
    uint16_t port = 0;
    if (eve_parse_discovery_reply(reply, &port)) {
      start_ws(g_udp.remoteIP().toString(), port);
    }
  }
}

void eve_link_begin(const EveLinkHooks& hooks) {
  g_hooks = hooks;
  g_ws.onEvent(on_event);
  g_ws.setReconnectInterval(2000);
  g_ws.enableHeartbeat(5000, 3000, 2);
#ifdef EVE_SERVER_HOST
  start_ws(EVE_SERVER_HOST, EVE_SERVER_PORT);
#else
  g_udp_open = g_udp.begin(DISCOVERY_LOCAL_PORT);
  Serial.printf("LINK: looking for the server (udp %u)\n", (unsigned)DISCOVERY_PORT);
#endif
}

void eve_link_tick() {
  if (WiFi.status() != WL_CONNECTED) return;
  if (g_ws_started) {
    g_ws.loop();
#ifndef EVE_SERVER_HOST
    // The same server may be back soon. After a while, look for it again.
    if (!g_hello_ok && g_lost_at != 0 && millis() - g_lost_at > RETRY_SAME_SERVER_MS) {
      g_ws.disconnect();
      g_ws_started = false;
      g_lost_at = 0;
      Serial.println("LINK: server is gone, searching again");
    }
#endif
    return;
  }
  if (g_udp_open) probe_for_server();
}

bool eve_link_connected() {
  return g_ws_started && g_hello_ok;
}

void eve_link_send_touch() {
  if (!eve_link_connected()) return;
  g_ws.sendTXT("{\"t\":\"touch\"}");
}

void eve_link_send_mic(const int16_t* pcm, size_t samples) {
  if (!eve_link_connected() || samples == 0 || samples > MAX_MIC_SAMPLES) return;
  static uint8_t frame[1 + MAX_MIC_SAMPLES * 2];
  frame[0] = EVE_FRAME_MIC;
  memcpy(frame + 1, pcm, samples * sizeof(int16_t));
  g_ws.sendBIN(frame, 1 + samples * sizeof(int16_t));
}

void eve_link_send_play_done() {
  if (!eve_link_connected()) return;
  g_ws.sendTXT("{\"t\":\"play_done\"}");
}
