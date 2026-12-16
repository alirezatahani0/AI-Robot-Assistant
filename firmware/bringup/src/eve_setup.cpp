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
  char password[9];  // hotspot password, 8 characters (the WPA2 minimum)
  char pop[9];       // proof-of-possession code
  char qr[200];
  eve_setup_name(name, sizeof(name), mac);
  eve_gen_code(password, 8, rnd32);
  eve_gen_code(pop, 8, rnd32);
  if (eve_build_setup_qr(qr, sizeof(qr), name, password, pop) < 0) {
    ui.show_text("SETUP ERROR", "restarting");
    delay(2000);
    ESP.restart();
  }

  g_got_creds = g_failed = g_saved = g_ended = false;
  // The Arduino WiFiProv class also links the Bluetooth stack (about 800 KB), which does
  // not fit next to the face images. So this starts the hotspot-only scheme directly.
  wifiLowLevelInit(true);
  wifi_prov_mgr_config_t config;
  memset(&config, 0, sizeof(config));
  config.scheme = wifi_prov_scheme_softap;
  const wifi_prov_event_handler_t scheme_handler = WIFI_PROV_EVENT_HANDLER_NONE;
  memcpy(&config.scheme_event_handler, &scheme_handler, sizeof(scheme_handler));
  if (wifi_prov_mgr_init(config) != ESP_OK ||
      // Security 1: X25519 key exchange, AES-CTR, and the pop code as the shared secret.
      wifi_prov_mgr_start_provisioning(WIFI_PROV_SECURITY_1, pop, name, password) != ESP_OK) {
    ui.show_text("SETUP ERROR", "restarting");
    delay(2000);
    ESP.restart();
  }
  // Only the QR and the screen carry the codes. Nothing secret goes to the serial log.
  Serial.printf("SETUP: hotspot %s is up, scan the QR on the robot screen\n", name);
  ui.show_qr(qr, name, password, pop);

  const uint32_t started = millis();
  while ((uint32_t)(millis() - started) < EVE_SETUP_WINDOW_MS) {
    delay(100);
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
      ui.show_qr(qr, name, password, pop);
    } else if (g_got_creds) {
      g_got_creds = false;
      ui.show_text("CONNECTING", "please wait");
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
