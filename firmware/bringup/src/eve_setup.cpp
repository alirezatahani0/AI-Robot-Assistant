#include "eve_setup.h"

#include <Arduino.h>
#include <DNSServer.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_system.h>
#include <esp_wifi.h>

#include "eve_setup_codes.h"

static constexpr int MAX_NETWORKS = 12;
static constexpr uint32_t CONNECT_TIMEOUT_MS = 20000;

static volatile int g_note = 0;       // latest status for the screen, see note_text()
static volatile bool g_pending = false;  // the phone sent Wi-Fi details that are not tried yet
static String g_pending_ssid;
static String g_pending_pass;
static String g_networks[MAX_NETWORKS];
static int g_network_count = 0;
static String g_name;                 // hotspot name, for the page title
static WebServer g_server(80);
static DNSServer g_dns;

static uint32_t rnd32() { return esp_random(); }

bool eve_setup_is_provisioned() {
  WiFi.mode(WIFI_STA);  // starts the Wi-Fi driver so the saved config can be read
  wifi_config_t conf;
  if (esp_wifi_get_config(WIFI_IF_STA, &conf) != ESP_OK) return false;
  return conf.sta.ssid[0] != 0;
}

void eve_setup_wipe() {
  WiFi.mode(WIFI_STA);
  esp_wifi_restore();  // erases the saved Wi-Fi config from flash
}

static void on_event(arduino_event_id_t event, arduino_event_info_t info) {
  (void)info;
  switch (event) {
    case ARDUINO_EVENT_WIFI_AP_STACONNECTED:
      Serial.println("SETUP: a phone joined the hotspot");
      g_note = 1;
      break;
    case ARDUINO_EVENT_WIFI_AP_STADISCONNECTED:
      Serial.println("SETUP: a phone left the hotspot");
      g_note = 2;
      break;
    case ARDUINO_EVENT_WIFI_AP_STAIPASSIGNED:
      Serial.println("SETUP: the phone got an address");
      g_note = 3;
      break;
    default:
      break;
  }
}

static const char* note_text(int note) {
  switch (note) {
    case 1: return "Phone joined hotspot";
    case 2: return "Phone left hotspot";
    case 3: return "Phone is connected";
    case 4: return "Setup page opened";
    default: return "";
  }
}

static void wait_for_tap(const EveSetupUi& ui) {
  while (ui.pad_down()) delay(20);  // let go of a press that may still be going
  delay(200);
  for (;;) {
    if (ui.pad_down()) {
      delay(40);
      if (ui.pad_down()) return;
    }
    delay(20);
  }
}

// ---- the setup page ----

static const char PAGE_HEAD[] =
    "<!doctype html><html><head><meta charset=utf-8>"
    "<meta name=viewport content='width=device-width,initial-scale=1'><title>EVE Wi-Fi</title>"
    "<style>body{font:17px -apple-system,Helvetica,Arial,sans-serif;background:#0b1730;color:#fff;"
    "margin:0;padding:22px;max-width:480px}h1{font-size:24px;margin:0 0 6px}"
    "p{color:#b8c4dd;line-height:1.4}label{display:block;margin:18px 0 6px;color:#9fb0d0;font-size:14px}"
    "select,input{width:100%;box-sizing:border-box;font-size:18px;padding:12px;border-radius:10px;"
    "border:0;background:#fff;color:#111}button{width:100%;margin-top:24px;padding:14px;font-size:19px;"
    "border:0;border-radius:12px;background:#35d2ff;color:#04223a;font-weight:700}"
    ".err{background:#5a1d2b;padding:10px 12px;border-radius:10px}</style></head><body>";

static void send_page(int code, const String& body) {
  g_server.sendHeader("Cache-Control", "no-store");
  g_server.send(code, "text/html", String(PAGE_HEAD) + body + "</body></html>");
}

static String form_page(const char* error) {
  String b = "<h1>Connect EVE to Wi-Fi</h1><p>Pick your home Wi-Fi and type its password. "
             "EVE saves it and restarts.</p>";
  if (error && *error) b += String("<p class=err>") + error + "</p>";
  b += "<form method=POST action=/save><label>Wi-Fi network</label><select name=ssid>";
  char esc[200];
  for (int i = 0; i < g_network_count; i++) {
    eve_html_escape(esc, sizeof(esc), g_networks[i].c_str());
    b += String("<option value=\"") + esc + "\">" + esc + "</option>";
  }
  b += "<option value=''>Other (type it below)</option></select>"
       "<label>Or type the network name</label><input name=manual autocapitalize=none "
       "autocorrect=off placeholder='Only if it is not in the list'>"
       "<label>Password</label><input name=pass type=password autocapitalize=none autocorrect=off>"
       "<button type=submit>Connect</button></form>";
  return b;
}

static void handle_root() {
  g_note = 4;
  send_page(200, form_page(nullptr));
}

static void handle_save() {
  String ssid = g_server.arg("manual");
  ssid.trim();
  if (ssid.isEmpty()) ssid = g_server.arg("ssid");
  const String pass = g_server.arg("pass");
  if (!eve_wifi_credentials_ok(ssid.c_str(), pass.c_str())) {
    send_page(400, form_page("Choose a network. A Wi-Fi password has 8 to 63 characters."));
    return;
  }
  g_pending_ssid = ssid;
  g_pending_pass = pass;
  g_pending = true;
  send_page(200,
            "<h1>Trying to connect...</h1><p>Look at the robot's screen.</p>"
            "<p><b>WIFI SAVED</b>: you are done. EVE restarts and joins your Wi-Fi.</p>"
            "<p><b>WIFI FAILED</b>: the password was wrong. Join the EVE hotspot again and retry.</p>");
}

// Phones probe a few well-known addresses to find out whether a hotspot has internet.
// Sending them to the setup page makes the page open by itself.
static void handle_redirect() {
  g_server.sendHeader("Location", "http://192.168.4.1/", true);
  g_server.sendHeader("Cache-Control", "no-store");
  g_server.send(302, "text/plain", "");
}

static void scan_networks() {
  g_network_count = 0;
  WiFi.mode(WIFI_STA);
  const int found = WiFi.scanNetworks();
  for (int i = 0; i < found && g_network_count < MAX_NETWORKS; i++) {
    const String ssid = WiFi.SSID(i);
    if (ssid.isEmpty()) continue;
    bool seen = false;
    for (int j = 0; j < g_network_count; j++) {
      if (g_networks[j] == ssid) seen = true;
    }
    if (!seen) g_networks[g_network_count++] = ssid;
  }
  WiFi.scanDelete();
}

void eve_setup_run(const EveSetupUi& ui) {
  WiFi.onEvent(on_event);
  ui.show_text("WIFI SETUP", "looking for Wi-Fi");
  scan_networks();

  uint8_t mac[6] = {0};
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  char name[16];
  char password[11];  // hotspot password, 10 characters
  char qr[80];
  eve_setup_name(name, sizeof(name), mac);
  eve_gen_code(password, 10, rnd32);
  if (eve_build_wifi_qr(qr, sizeof(qr), name, password) < 0) {
    ui.show_text("SETUP ERROR", "restarting");
    delay(2000);
    ESP.restart();
  }
  g_name = name;

  g_pending = false;
  g_note = 0;
  WiFi.mode(WIFI_AP_STA);
  // WPA2, channel 1, hidden=false, at most 2 phones.
  if (!WiFi.softAP(name, password, 1, 0, 2)) {
    ui.show_text("SETUP ERROR", "restarting");
    delay(2000);
    ESP.restart();
  }
  delay(100);
  g_dns.start(53, "*", WiFi.softAPIP());
  g_server.on("/", HTTP_GET, handle_root);
  g_server.on("/save", HTTP_POST, handle_save);
  g_server.onNotFound(handle_redirect);
  g_server.begin();
  // Only the screen carries the password. Nothing secret goes to the serial log.
  Serial.printf("SETUP: hotspot %s is up (%d networks nearby)\n", name, g_network_count);

  bool codes_page = false;
  bool pad_was_down = ui.pad_down();
  int shown_note = 0;
  auto draw_page = [&]() {
    if (codes_page) {
      ui.show_codes(name, password);
    } else {
      ui.show_qr(qr);
    }
    if (codes_page && shown_note) ui.show_note(note_text(shown_note));  // the QR page shows only the QR
  };
  draw_page();

  const uint32_t started = millis();
  while ((uint32_t)(millis() - started) < EVE_SETUP_WINDOW_MS) {
    g_dns.processNextRequest();
    g_server.handleClient();
    delay(5);

    if (g_pending) {
      g_pending = false;
      ui.show_text("CONNECTING", "please wait");
      WiFi.begin(g_pending_ssid.c_str(), g_pending_pass.c_str());  // also saves them in flash
      const uint32_t t0 = millis();
      while (WiFi.status() != WL_CONNECTED && (uint32_t)(millis() - t0) < CONNECT_TIMEOUT_MS) {
        g_dns.processNextRequest();
        g_server.handleClient();
        delay(50);
      }
      if (WiFi.status() == WL_CONNECTED) {
        Serial.println("SETUP: connected, saving and restarting");
        ui.show_text("WIFI SAVED", "restarting");
        delay(2500);
        ESP.restart();
      }
      Serial.println("SETUP: could not connect with those details");
      WiFi.disconnect(false, true);  // forget the details that did not work
      ui.show_text("WIFI FAILED", "check password");
      delay(3500);
      draw_page();
    }

    // A tap on the pad flips between the QR and the big-letter codes.
    const bool down = ui.pad_down();
    if (down && !pad_was_down) {
      codes_page = !codes_page;
      draw_page();
    }
    pad_was_down = down;

    const int note = g_note;
    if (note != shown_note) {
      shown_note = note;
      draw_page();
    }
  }

  // The window is over: close the hotspot so it cannot be tried forever.
  g_server.stop();
  g_dns.stop();
  WiFi.softAPdisconnect(true);
  eve_setup_wipe();  // never keep details that were tried and failed
  ui.show_text("SETUP PAUSED", "tap the pad to retry");
  wait_for_tap(ui);
  ESP.restart();  // a fresh session with a new password
}
