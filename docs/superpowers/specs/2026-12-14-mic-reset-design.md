# Mic reset design

## Goal

Replace the current robot mic setup with only the code required to run the mic. Touch, the face, the speaker, the robot mic stream, and the server capture stay in place.

## Current state

The firmware installs an INMP441 I2S receiver on `I2S_NUM_0` with stereo 32-bit Philips settings, converts the even slot with `raw >> 16`, and streams int16 PCM on TCP 8081. HTTP probes `/micclk`, `/micframe`, `/micbin`, and `/micraw` were added while diagnosing a silent or noisy mic. Those probes are removed. The driver is rebuilt as one minimal receive path.

The live wiring stays:

- BCLK GPIO 26
- WS GPIO 25
- SD GPIO 35
- L/R tied to GND

## What stays

- pin constants for BCLK, WS, and SD
- TCP port 8081 and the `MIC1` stream
- `mic_server_poll()`
- `record_pcm()` and the sample conversion helper
- server `EspMic`, mic port config, and the existing mic tests
- touch on GPIO 4, face playback, and speaker playback on `I2S_NUM_1`
- `/facestat`, which reports the face pack, not the mic

## What is removed

- `/micclk`
- `/micframe`
- `/micbin`
- `/micraw`
- `soc/i2s_struct.h`
- `soc/gpio_sig_map.h`
- `soc/gpio_struct.h`

## Minimal mic driver

`mic_begin()` installs one I2S receive driver and nothing else:

- port `I2S_NUM_0`
- master receive
- sample rate 16000
- 32-bit samples and 32 bits per channel
- stereo `I2S_CHANNEL_FMT_RIGHT_LEFT`
- Philips `I2S_COMM_FORMAT_STAND_I2S`
- BCLK 26, WS 25, data in on SD 35
- APLL off
- MCLK pin left unused

After install, zero the DMA buffer, wait 300 ms, and discard eight reads. Return true only when install and pin setup succeed. Log `MIC: stereo 32-bit SD=35 rate=16000`.

Sample conversion stays `sat_i16(raw >> 16)`. The stream and `record_pcm()` keep the even stereo word, which is the left slot selected by L/R tied to GND.

## Behavior

The board boots, shows the face, accepts OTA, plays speaker audio, and streams robot mic PCM after a touch arms `/ptt`. The four diagnostic paths return 404.

## Upload and check

Upload the firmware over Wi-Fi. Confirm HTTP still answers, the removed probe paths return 404, and TCP 8081 returns a `MIC1` header at 16000 Hz followed by PCM bytes. A spoken listen turn is checked only after the user says they are ready to speak.
