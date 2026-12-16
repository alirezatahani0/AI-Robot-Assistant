# Robot Wi-Fi setup (no Wi-Fi details in the code)

The firmware no longer holds a Wi-Fi name or password. The robot gets them from a phone.

## Set up (first time, or after a reset)

1. Power on the robot. With no saved Wi-Fi it shows a **QR code** and starts its own hotspot, `EVE-XXXXXX`.
2. On the phone, install the free Espressif app **ESP SoftAP Provisioning** (iOS and Android).
3. Open it, tap **Provision Device**, and scan the QR code on the robot screen.
4. Pick your home Wi-Fi, type its password, and confirm. The robot says "WIFI SAVED" and restarts.

If the password is wrong, the robot says "WIFI FAILED" and shows the QR code again. The same session continues.

## Start over

Unplug the robot, then plug it in again **while holding the touch pad**. Keep holding for **3 seconds**; the screen counts down ("KEEP HOLDING"). The robot then forgets its Wi-Fi, shows "WIFI RESET", restarts, and shows the QR code. Let go early and it just boots normally.

This is done at power-on because the pad's output can drop after a few seconds of a long touch, so a long hold while running is not reliable.

## What protects it

| Risk | Protection |
|---|---|
| Someone joins the setup hotspot | The hotspot is WPA2 with a random 8-character password that only the screen and QR show. |
| Someone listens to the setup | The app and the robot create a shared key (X25519) and encrypt everything with AES-CTR. The Wi-Fi details only travel inside that channel. |
| Someone nearby runs setup first | Setup needs the random 8-character proof-of-possession code, which only the QR and screen show. |
| Codes get stolen from a sticker or the logs | There is no sticker. Codes are made fresh for each setup session, never stored, and never printed to the serial log. |
| Setup stays open forever | The hotspot closes after 5 minutes. The robot then says "SETUP PAUSED", and a tap on the pad starts a new session with new codes. |
| Someone resets it remotely | Reset needs the robot to be power-cycled while the pad is held, so it needs hands on the robot. |
| A failed attempt leaves bad details behind | When the window ends without success, the robot wipes the saved Wi-Fi. |

## Honest limits

- **Security 1, not 2.** The Arduino core used here (ESP-IDF 4.4) offers only Espressif "Security 1". Security 2 (SRP) needs ESP-IDF 5. Security 1 with a random code is still encrypted and authenticated by the code.
- **Saved Wi-Fi is not encrypted in flash.** Encrypting it needs flash encryption, which burns one-way eFuses. It was left out on purpose, so test boards stay recoverable. Do that as a separate hardening step for a production unit.
- **Hotspot only, no Bluetooth.** The Arduino `WiFiProv` class also links the Bluetooth stack (about 800 KB), which does not fit next to the face images. The hotspot scheme alone uses about 100 KB.
- **The robot token and server are not part of setup yet.** `ROBOT_TOKEN` still comes from `secrets.h`, and the server is still found by UDP discovery on the local network.
- **The server link is still plain `ws://` on your LAN.** Moving it to `wss://` with a pinned certificate is a separate step.

## For developers

To skip the phone setup, define `WIFI_SSID` and `WIFI_PASS` in `firmware/bringup/include/secrets.h`. They are used only when no Wi-Fi is saved in flash.

Check the helpers on the host:

```
g++ -std=c++17 -Wall -Ifirmware/bringup/include firmware/bringup/test_eve_setup.cpp -o /tmp/test_eve_setup && /tmp/test_eve_setup
```

Build: `cd firmware/bringup && pio run -e esp32dev`. Flash over USB or with `-e esp32dev_ota -t upload`.
A robot that already has Wi-Fi saved keeps using it after the update.
