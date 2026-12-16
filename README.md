# Robot — host + ESP32 desk face

Assistant-robot host for an **ESP32 + ST7789** desk robot. Voice uses **OpenAI Realtime** (BOOT → live mic ↔ ESP speaker). Local Whisper STT, system TTS, and the Claude text agent were removed.

## Quick start (macOS / Linux)

Requires **Python 3.12+** and [uv](https://docs.astral.sh/uv/).

```bash
# Install uv if needed: curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync
cp .env.example .env   # set OPENAI_API_KEY + ROBOT_TOKEN

# Check audio devices + pin maps
uv run robot status

# LCD eye demo on the Mac (no ESP32 needed)
uv run robot eyes

# NestJS EVE server + personality dashboard (Mac now, cloud later)
brew services start mongodb-community
# If Homebrew refuses the untrusted tap, start the installed server directly:
# mongod --config /opt/homebrew/etc/mongod.conf --fork
cd server && npm install && npm start
# Dashboard: http://127.0.0.1:8787/dashboards/default
# Heard text: http://127.0.0.1:8787/dashboards/default/logs/heard
# Instructions: http://127.0.0.1:8787/dashboards/default/logs/instructions
# User guide: docs/user-guide.md
# Mac executor commands: executor/commands.md
# Compass: mongodb://127.0.0.1:27017  database eve
# collections: eves, instruction_logs, heard_logs

# BOOT → OpenAI Realtime one-shot → play on ESP → close socket
uv run --env-file .env robot loop --speaker esp32

# One Realtime turn (waits for BOOT with --speaker esp32)
uv run --env-file .env robot once --speaker esp32

# Record mic to WAV (no transcription)
uv run robot record --seconds 8
```

Idle means **no** OpenAI connection. On BOOT (or Enter with `--no-boot`) the host opens Realtime, streams the laptop mic live with **server VAD** (reply starts when you stop talking), plays the reply on the ESP, then **closes** the socket and returns to idle.

## What shipped

| Package | Role |
|---------|------|
| `robot.device` | `Microphone` / `Speaker` / `Display`; `Laptop*` + `Esp32*` adapters + pin maps |
| `robot.display` | Eye animation demo on `Display` |
| `robot.realtime` | OpenAI Realtime one-shot voice turns |
| `robot.pipeline` | Mic/speaker helpers + Realtime wiring |
| `robot.main` | CLI: `status`, `eyes`, `once`, `loop`, `record` |

## Architecture

```
robot ──▶ finds the server (UDP) ──▶ one WebSocket /robot ──▶ hello + token
touch ──▶ open Realtime WS ──▶ robot streams mic audio ──▶ audio reply ──▶ robot speaker
              ▲                                                  │
              └──────── close socket after response.done ────────┘
```

## Empty / error cases

- **No mic / permission denied** — grant OS mic access; or use `--file` / `record`.
- **Silence / no speech before timeout** — turn skipped; touch the pad again.
- **Missing WAV** — file-not-found from `--file`.
- **Missing `OPENAI_API_KEY`** — Realtime turns fail with a clear message.

## ST7789 LCD wiring (ESP32 DevKit defaults)

1.69" ST7789 panels on this project are **280×240** landscape. Module silk labels **SCL / SDA mean SPI SCK / MOSI**, not I2C. Wire DC, CS, RES, and BLK as well.

| Module pin | Signal | ESP32 GPIO |
|------------|--------|------------|
| GND | Ground | GND |
| VCC | 3.3 V power | 3V3 |
| SCL | SPI SCK | **18** |
| SDA | SPI MOSI | **23** |
| RES | Reset | **17** |
| DC | Data/Command | **2** |
| CS | Chip Select | **5** |
| BLK | Backlight | **32** |

Laptop stand-in (no hardware): `uv run robot eyes` opens a pygame window with a blink / look demo.

## INMP441 mic + MAX98357A speaker (ESP32 DevKit)

Power from USB. Keep LCD wiring as above — these GPIOs do not overlap.

### INMP441 (I2S mic)

| Module pin | Signal | ESP32 |
|------------|--------|-------|
| VDD | 3.3 V | **3V3** |
| GND | Ground | **GND** |
| L/R | Left channel select | **GND** |
| WS | Word select | **25** |
| SCK | Bit clock | **26** |
| SD | Data out | **35** |

### MAX98357A (I2S amp) + speaker

| Module pin | Signal | ESP32 / part |
|------------|--------|--------------|
| VIN | 5 V | **5V** |
| GND | Ground | **GND** |
| BCLK | Bit clock | **27** |
| LRC | Word select | **14** |
| DIN | Data in | **22** |
| SD | Enable (must be HIGH) | **13** |
| + / − | Speaker | 4 Ω 3 W speaker |

Firmware drives GPIO **13** HIGH so the amp leaves shutdown. Without `SD → 13`, this module stays silent.

Bring-up firmware (`firmware/bringup`) plays a short beep on boot (press **BOOT** for another), prints mic RMS on serial, and keeps the happy idle face. OTA: `pio run -e esp32dev_ota -t upload`.

## Next

- Roadmap: open `docs/roadmap.html` (Mac actions, sales, fun, hardware).
- Optional Realtime tools (live prices / web search) when needed.
- ESP onboard mic instead of laptop mic.

## Project layout

```
src/robot/
  device/     # I/O adapters (laptop, esp32) + pin maps
  display/    # eye animations on Display
  realtime/   # OpenAI Realtime one-shot sessions
  pipeline.py
  main.py     # CLI
firmware/bringup/   # ESP32 face + I2S + OTA
```
