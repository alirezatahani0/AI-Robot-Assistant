#pragma once

// Copy to secrets.h (gitignored) and fill in real values.
#define WIFI_SSID "your-ssid"
#define WIFI_PASS "your-password"
#define OTA_HOSTNAME "robot-bringup"
#define OTA_PASSWORD "robot-ota"
// Shared secret with the Eve server: same value as ROBOT_TOKEN in the repo .env.
#define ROBOT_TOKEN "change-me-to-a-long-random-value"
// Optional: skip discovery and connect to a fixed server (for a cloud server later).
// #define EVE_SERVER_HOST "eve.example.com"
// #define EVE_SERVER_PORT 8787
