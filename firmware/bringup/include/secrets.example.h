#pragma once

// Copy to secrets.h (gitignored) and fill in real values.
// Wi-Fi is NOT set here. On first boot the robot shows a QR code; scan it with the
// Espressif "ESP SoftAP Provisioning" phone app. Power on holding the touch pad 3 s to redo it.
// Developer shortcut only (skips the phone setup): define WIFI_SSID and WIFI_PASS here.
// #define WIFI_SSID "your-ssid"
// #define WIFI_PASS "your-password"
#define OTA_HOSTNAME "robot-bringup"
#define OTA_PASSWORD "robot-ota"
// Shared secret with the Eve server: same value as ROBOT_TOKEN in the repo .env.
#define ROBOT_TOKEN "change-me-to-a-long-random-value"
// Optional: skip discovery and connect to a fixed server (for a cloud server later).
// #define EVE_SERVER_HOST "eve.example.com"
// #define EVE_SERVER_PORT 8787
