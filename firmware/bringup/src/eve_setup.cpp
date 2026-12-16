#include "eve_setup.h"

#include <Arduino.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <esp_system.h>
#include <wifi_provisioning/manager.h>
#include <wifi_provisioning/scheme_softap.h>

#include "eve_setup_codes.h"

bool wifiLowLevelInit(bool persistent);  // from the Arduino WiFi library

static volatile bool g_got_creds = false;  // the phone sent Wi-Fi details, the robot is trying them
static volatile bool g_failed = false;     // the details did not work (wrong password or no such network)
static volatile bool g_saved = false;      // the details worked
static volatile bool g_ended = false;      // the provisioning service has shut down
static volatile int g_note = 0;            // latest status for the screen, see note_text()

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
    case ARDUINO_EVENT_PROV_START:
      Serial.println("SETUP: provisioning service started");
      break;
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
    case ARDUINO_EVENT_PROV_CRED_RECV:
      g_got_creds = true;
      break;
    case ARDUINO_EVENT_PROV_CRED_FAIL:
      g_failed = true;
      break;
    case ARDUINO_EVENT_PROV_CRED_SUCCESS:
      g_saved = true;
      break;
    case ARDUINO_EVENT_PROV_END:
      g_ended = true;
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

void eve_setup_run(const EveSetupUi& ui) {
  WiFi.onEvent(on_event);

  uint8_t mac[6] = {0};
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  char name[16];
  char password[11];  // hotspot password, 10 characters
  char pop[11];       // proof-of-possession code
  char qr[200];
  eve_setup_name(name, sizeof(name), mac);
  eve_gen_code(password, 10, rnd32);
  eve_gen_code(pop, 10, rnd32);
  if (eve_build_setup_qr(qr, sizeof(qr), name, password, pop) < 0) {
    ui.show_text("SETUP ERROR", "restarting");
    delay(2000);
    ESP.restart();
  }

  g_got_creds = g_failed = g_saved = g_ended = false;
  g_note = 0;
  // The Arduino WiFiProv class also links the Bluetooth stack (about 800 KB), which does
  // not fit next to the face images. So this starts the hotspot-only scheme directly.
  wifiLowLevelInit(true);
  wifi_prov_mgr_config_t config;
  memset(&config, 0, sizeof(config));
  config.scheme = wifi_prov_scheme_softap;
  const wifi_prov_event_handler_t scheme_handler = WIFI_PROV_EVENT_HANDLER_NONE;
  memcpy(&config.scheme_event_handler, &scheme_handler, sizeof(scheme_handler));
  const esp_err_t init_err = wifi_prov_mgr_init(config);
  const esp_err_t start_err =
      init_err == ESP_OK
          // Security 1: X25519 key exchange, AES-CTR, and the pop code as the shared secret.
          ? wifi_prov_mgr_start_provisioning(WIFI_PROV_SECURITY_1, pop, name, password)
          : init_err;
  if (init_err != ESP_OK || start_err != ESP_OK) {
    Serial.printf("SETUP: could not start (init=%d start=%d)\n", (int)init_err, (int)start_err);
    ui.show_text("SETUP ERROR", "restarting");
    delay(2000);
    ESP.restart();
  }
  // Only the screen carries the codes. Nothing secret goes to the serial log.
  Serial.printf("SETUP: hotspot %s is up, scan the QR on the robot screen\n", name);

  bool codes_page = false;
  bool pad_was_down = ui.pad_down();
  int shown_note = 0;
  auto draw_page = [&]() {
    if (codes_page) {
      ui.show_codes(name, password, pop);
    } else {
      ui.show_qr(qr);
    }
    if (shown_note) ui.show_note(note_text(shown_note));
  };
  draw_page();

  const uint32_t started = millis();
  while ((uint32_t)(millis() - started) < EVE_SETUP_WINDOW_MS) {
    delay(50);
    if (g_saved) {
      ui.show_text("WIFI SAVED", "restarting");
      const uint32_t t0 = millis();
      while (!g_ended && (uint32_t)(millis() - t0) < 5000) delay(50);  // let the phone get its answer
      delay(500);
      ESP.restart();
    }
    if (g_failed) {
      g_failed = false;
      g_got_creds = false;
      ui.show_text("WIFI FAILED", "check password");
      delay(3500);
      draw_page();
    } else if (g_got_creds) {
      g_got_creds = false;
      ui.show_text("CONNECTING", "please wait");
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
  wifi_prov_mgr_stop_provisioning();
  delay(500);
  WiFi.softAPdisconnect(true);
  eve_setup_wipe();  // never keep details that were tried and failed
  ui.show_text("SETUP PAUSED", "tap the pad to retry");
  wait_for_tap(ui);
  ESP.restart();  // a fresh session with new codes
}
