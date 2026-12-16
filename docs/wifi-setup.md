# Robot Wi-Fi setup (no Wi-Fi details in the code)

The firmware holds no Wi-Fi name or password. The robot gets them from a phone. No phone app is needed.

## Set up (first time, or after a reset)

1. Power on the robot. With no saved Wi-Fi it shows a **QR code** and starts its own hotspot, `EVE-XXXXXX`.
2. Open the phone's normal **Camera** and point it at the QR code. Tap the "Join network" banner.
   - No camera prompt? Tap the pad (the QR screen has no text). The screen then shows the hotspot name and password in big letters. Join it by hand in the phone's Wi-Fi settings.
3. A setup page opens by itself. If it doesn't, open any website, or go to `http://192.168.4.1`.
4. Pick your home Wi-Fi, type its password, and tap **Connect**.
5. The robot shows "WIFI SAVED" and restarts. The bottom line of its screen shows progress: "Phone joined hotspot", "Phone is connected", "Setup page opened".

A wrong password shows "WIFI FAILED" on the robot, and the setup page stays available. Join the hotspot again if the phone dropped it, and retry.

## Start over

Unplug the robot, then plug it in again **while holding the touch pad**. Keep holding for **3 seconds**; the screen counts down ("KEEP HOLDING"). The robot then forgets its Wi-Fi, shows "WIFI RESET", restarts, and shows the QR code. Let go early and it just boots normally.

This is done at power-on because the pad's output can drop after a few seconds of a long touch, so a long hold while running is not reliable.

## What protects it

| Risk | Protection |
|---|---|
| Someone joins the setup hotspot | The hotspot is WPA2 with a random 10-character password that only the robot's screen and QR show. It is new for every setup session and never stored or logged. |
| Someone listens to the setup | The hotspot is WPA2 encrypted (AES). The Wi-Fi password you type travels only inside that link. |
| Setup stays open forever | The hotspot closes after 5 minutes. The robot then says "SETUP PAUSED", and a tap on the pad starts a new session with a new password. |
| Someone resets it remotely | Reset needs the robot to be power-cycled while the pad is held, so it needs hands on the robot. |
| A failed attempt leaves bad details behind | A wrong password is erased right away, and when the window ends without success the saved Wi-Fi is wiped. |

## Honest limits

- **The protection is the hotspot's WPA2 password, not a second code.** Anyone who can see the robot's screen can set it up. That is the same trust as having the robot in your hands.
- **The page uses plain HTTP inside the WPA2 hotspot.** That is fine for a private, random-password hotspot, but it is not end-to-end encrypted.
- **Why not the Espressif app?** I first built setup on Espressif's provisioning protocol (encrypted on top of WPA2). Their current iPhone app asks for a newer security version (Security 2) that the Arduino core used here (ESP-IDF 4.4) does not have, so every session failed with "Security version mismatch". The web page works on every phone with nothing to install.
- **Saved Wi-Fi is not encrypted in flash.** Encrypting it needs flash encryption, which burns one-way eFuses. It was left out on purpose, so test boards stay recoverable. Do that as a separate hardening step for a production unit.
- **The robot token and server are not part of setup yet.** `ROBOT_TOKEN` still comes from `secrets.h`, and the server is still found by UDP discovery on the local network.
- **The server link is still plain `ws://` on your LAN.** Moving it to `wss://` with a pinned certificate is a separate step.

## For developers

To skip the phone setup, define `WIFI_SSID` and `WIFI_PASS` in `firmware/bringup/include/secrets.h`. They are used only when no Wi-Fi is saved in flash.

Check the helpers on the host:

```
g++ -std=c++17 -Wall -Ifirmware/bringup/include firmware/bringup/test_eve_setup.cpp -o /tmp/test_eve_setup && /tmp/test_eve_setup
```

Build: `cd firmware/bringup && pio run -e esp32dev`. Flash over USB, or with `-e esp32dev_ota -t upload` when the robot is on your Wi-Fi.
A robot that already has Wi-Fi saved keeps using it after the update.
