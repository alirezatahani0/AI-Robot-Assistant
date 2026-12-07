# Robot — host + ESP32 desk face

Assistant-robot host for an **ESP32 + ST7789** desk robot. The Mac/Linux host drives the text agent and (next) **OpenAI Realtime** mic ↔ ESP audio. Local Whisper STT and system TTS were removed.

## Quick start (macOS / Linux)

Requires **Python 3.12+** and [uv](https://docs.astral.sh/uv/).

```bash
# Install uv if needed: curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync

# Check audio devices + pin maps
uv run robot status

# LCD eye demo on the Mac (240×240 pygame window — no ESP32 needed)
uv run robot eyes

# Text → agent (stub by default; use --agent claude with ANTHROPIC_API_KEY)
uv run robot once --text "hello"

# Interactive typed loop
uv run robot loop --text-loop

# BOOT → OpenAI Realtime one-shot → play on ESP → close socket
# Requires OPENAI_API_KEY in .env
uv run --env-file .env robot loop --speaker esp32

# One Realtime turn from mic (optional --wait-boot)
uv run --env-file .env robot once --duration 5 --speaker esp32

# Record mic to WAV (no transcription)
uv run robot record --seconds 8
```

Idle means **no** OpenAI connection. On BOOT (or Enter with `--no-boot`) the host opens Realtime, streams the laptop mic live with **server VAD** (reply starts when you stop talking — not after a fixed 5s), plays the reply on the ESP, then **closes** the socket and returns to idle.

### Claude + ESP price LCD

```bash
cp .env.example .env   # set ANTHROPIC_API_KEY, ROBOT_ESP_HOST
uv run --env-file .env robot once --text "hello" --agent claude --speaker esp32
uv run --env-file .env robot loop --text-loop --agent claude --speaker esp32
```

## What shipped

| Package | Role |
|---------|------|
| `robot.device` | `Microphone` / `Speaker` / `Display`; `Laptop*` + `Esp32*` adapters + pin maps |
| `robot.display` | Eye animation demo on `Display` |
| `robot.agent` | `StubAgent` / `ClaudeAgent` |
| `robot.pipeline` | Mic/speaker helpers + text agent turns (Realtime next) |
| `robot.main` | CLI: `status`, `eyes`, `display demo`, `once`, `loop`, `record` |

## Architecture

```
┌─────────────┐                         ┌──────────────┐
│ Microphone  │──▶ (OpenAI Realtime) ──▶│ Agent / reply│──▶ Speaker / ESP
│ (device I/O)│      pending            │ Claude/stub  │    + price LCD
└─────────────┘                         └──────────────┘

Display ──▶ eyes (`robot eyes` / pygame today; Esp32Display later)
```

- Keep **device I/O behind adapters**. Firmware implements capture/play/draw — or streams PCM to this host.
- Text agent works now; Realtime replaces the old STT → TTS chain.

## Empty / error cases

- **No mic / permission denied** — clear message; use `--text` / `--text-loop`, or `record` after fixing permissions.
- **Silence / empty audio** — turn skipped.
- **Audio without Realtime** — skipped with a pending message.
- **Missing WAV** — file-not-found from `--file`.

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
| SD | Data out | **34** |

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

Bring-up firmware (`firmware/bringup`) plays a short beep on boot (press **BOOT** for another), prints mic RMS on serial, and keeps cycling faces. OTA: `pio run -e esp32dev_ota -t upload`.

## Next

- Wire **OpenAI Realtime** (set `OPENAI_API_KEY`) for live mic ↔ ESP speaker audio.
- Keep the Python `Microphone` / `Speaker` / `Display` interfaces stable.

## Project layout

```
src/robot/
  device/     # I/O adapters (laptop, esp32) + pin maps
  display/    # eye animations on Display
  agent/      # StubAgent / ClaudeAgent
  pipeline.py
  main.py     # CLI
firmware/bringup/   # ESP32 face + I2S + OTA
```
