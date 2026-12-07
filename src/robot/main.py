"""CLI entrypoint: host device helpers + text agent (Realtime audio next)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from robot.agent import ClaudeAgent, StubAgent
from robot.device import (
    DEFAULT_INMP441_PINS,
    DEFAULT_MAX98357A_PINS,
    DEFAULT_ST7789_PINS,
    ST7789_HEIGHT,
    ST7789_WIDTH,
    DeviceError,
    Esp32Display,
    Esp32Speaker,
    LaptopDisplay,
    LaptopMicrophone,
    LaptopSpeaker,
    describe_host,
)
from robot.conversation_log import ConversationLog, DEFAULT_LOG_PATH
from robot.display import run_eye_demo
from robot.pipeline import REALTIME_PENDING, VoicePipeline, load_wav_mono, save_wav_mono


def build_pipeline(args: argparse.Namespace) -> VoicePipeline:
    mic = LaptopMicrophone()

    speaker_kind = getattr(args, "speaker", "laptop")
    if speaker_kind == "esp32":
        speaker = Esp32Speaker.from_url(
            getattr(args, "esp_url", None)
            or os.environ.get("ROBOT_ESP_URL", "")
            or os.environ.get("ROBOT_ESP_HOST", "192.168.0.102")
        )
        print(f"Speaker: ESP32 @ {speaker.host}:{speaker.port}", flush=True)
    else:
        speaker = LaptopSpeaker()

    agent_kind = getattr(args, "agent", "stub")
    if agent_kind == "claude":
        agent = ClaudeAgent()
        print(f"Agent: Claude ({agent.model})", flush=True)
    else:
        agent = StubAgent()
        print("Agent: StubAgent", flush=True)

    print(REALTIME_PENDING, flush=True)
    return VoicePipeline(microphone=mic, speaker=speaker, agent=agent)


def cmd_status(args: argparse.Namespace) -> int:
    print(f"Host: {describe_host()}")
    mic = LaptopMicrophone()
    speaker = LaptopSpeaker()
    try:
        inputs = mic.list_devices()
        outputs = speaker.list_devices()
    except DeviceError as exc:
        print(f"Audio error: {exc}", file=sys.stderr)
        return 1

    print(f"Input devices ({len(inputs)}):")
    for name in inputs or ["(none)"]:
        print(f"  - {name}" if inputs else f"  {name}")

    print(f"Output devices ({len(outputs)}):")
    for name in outputs or ["(none)"]:
        print(f"  - {name}" if outputs else f"  {name}")

    print("STT/TTS: removed — OpenAI Realtime next")
    print("Agent: StubAgent | Claude (`--agent claude`, needs ANTHROPIC_API_KEY)")
    print("Speaker: laptop | esp32 (`--speaker esp32 --esp-url http://IP`)")
    print(f"LCD simulator: {ST7789_WIDTH}×{ST7789_HEIGHT} ST7789 (`robot eyes`)")
    print("ST7789 → ESP32 wiring (module SCL/SDA = SPI SCK/MOSI, not I2C):")
    for module, signal, gpio in DEFAULT_ST7789_PINS.as_table_rows():
        print(f"  {module:4}  {signal:14} → {gpio}")
    print("INMP441 mic → ESP32 (I2S RX, L/R → GND):")
    for module, signal, gpio in DEFAULT_INMP441_PINS.as_table_rows():
        print(f"  {module:4}  {signal:22} → {gpio}")
    print("MAX98357A amp → ESP32 (I2S TX, VIN → 5V):")
    for module, signal, gpio in DEFAULT_MAX98357A_PINS.as_table_rows():
        print(f"  {module:4}  {signal:22} → {gpio}")
    return 0


def cmd_eyes(args: argparse.Namespace) -> int:
    """Open the Mac ST7789 stand-in and run a blink / look demo."""
    if args.backend == "esp32":
        display = Esp32Display()
        print("ESP32 display stub — printing pin map, then refusing draws:")
        for module, signal, gpio in display.pins.as_table_rows():
            print(f"  {module:4}  {signal:14} → GPIO {gpio}")
        try:
            run_eye_demo(display, duration_sec=args.seconds)
        except DeviceError as exc:
            print(f"Expected stub: {exc}", file=sys.stderr)
            return 1
        return 0

    print(
        f"Opening {ST7789_WIDTH}×{ST7789_HEIGHT} LCD simulator "
        f"(scale={args.scale}). Close the window or wait {args.seconds:g}s.",
        flush=True,
    )
    try:
        display = LaptopDisplay(scale=args.scale, headless=args.headless)
    except DeviceError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    try:
        display.set_backlight(True)
        run_eye_demo(display, duration_sec=args.seconds)
    except DeviceError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        display.close()
    return 0


def cmd_once(args: argparse.Namespace) -> int:
    pipeline = build_pipeline(args)
    log = ConversationLog(getattr(args, "log_file", None) or DEFAULT_LOG_PATH)

    if args.text is not None:
        user = args.text.strip()
        if not user:
            print("Empty text; nothing to do.", file=sys.stderr)
            log.close()
            return 1
        result = pipeline.run_text_turn(user)
        log.record(result, source="text")
    elif args.file:
        try:
            chunk = load_wav_mono(args.file)
        except DeviceError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            log.close()
            return 1
        print(f"Loaded {args.file} ({chunk.duration_sec:.2f}s @ {chunk.sample_rate} Hz)")
        result = pipeline.run_audio_turn(chunk)
        log.record(result, source="file")
        print(result.reason or REALTIME_PENDING, flush=True)
    else:
        print(f"Listening for {args.duration:g}s …")
        try:
            chunk = pipeline.listen_once(duration_sec=args.duration)
        except DeviceError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            log.close()
            return 1
        result = pipeline.run_audio_turn(chunk)
        log.record(result, source="voice")
        print(result.reason or REALTIME_PENDING, flush=True)

    log.close()
    return 2 if result.skipped else 0


def cmd_loop(args: argparse.Namespace) -> int:
    pipeline = build_pipeline(args)
    log = ConversationLog(getattr(args, "log_file", None) or DEFAULT_LOG_PATH)

    if not args.text_loop:
        print(REALTIME_PENDING, file=sys.stderr)
        print("Use --text-loop for typed agent turns until Realtime lands.", file=sys.stderr)
        log.close()
        return 1

    print("Robot text loop (no TTS). Ctrl+C to quit.\n", flush=True)
    try:
        while True:
            try:
                user = input("You> ").strip()
            except EOFError:
                print()
                break
            if not user:
                continue
            if user.lower() in {"quit", "exit", "q"}:
                pipeline.speak("Goodbye!")
                break
            result = pipeline.run_text_turn(user)
            log.record(result, source="text")
            if result.reply_text.lower().rstrip("!") == "goodbye":
                break
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)
    log.close()
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    """Record the mic to a WAV file (no transcription)."""
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    mic = LaptopMicrophone()
    print(f"Recording {args.seconds:g}s → {out}", flush=True)
    try:
        chunk = mic.record(duration_sec=args.seconds, sample_rate=16_000)
    except DeviceError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    save_wav_mono(chunk, str(out))
    print(f"Saved {chunk.duration_sec:.2f}s @ {chunk.sample_rate} Hz", flush=True)
    return 0


def _add_backend_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--agent",
        choices=("stub", "claude"),
        default=os.environ.get("ROBOT_AGENT", "stub"),
        help="Brain backend (default: stub). Use claude with ANTHROPIC_API_KEY. Env: ROBOT_AGENT",
    )
    parser.add_argument(
        "--speaker",
        choices=("laptop", "esp32"),
        default=os.environ.get("ROBOT_SPEAKER", "esp32"),
        help="Speaker routing for ESP price LCD / future Realtime (default: esp32)",
    )
    parser.add_argument(
        "--esp-url",
        default=os.environ.get("ROBOT_ESP_URL") or os.environ.get("ROBOT_ESP_HOST"),
        help="ESP32 host for --speaker esp32 (e.g. 192.168.0.102). Env: ROBOT_ESP_URL",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="robot",
        description="Robot host: devices + text agent (STT/TTS removed; OpenAI Realtime next)",
    )
    _add_backend_flags(parser)
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show host + audio devices")
    _add_backend_flags(p_status)
    p_status.set_defaults(func=cmd_status)

    def _add_log_flag(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--log-file",
            default=os.environ.get("ROBOT_LOG_FILE", str(DEFAULT_LOG_PATH)),
            help="Append turns as JSONL (default: logs/conversation.jsonl)",
        )

    p_once = sub.add_parser("once", help="Single text turn (or record audio — Realtime pending)")
    _add_backend_flags(p_once)
    _add_log_flag(p_once)
    p_once.add_argument("--duration", type=float, default=4.0, help="Mic seconds")
    p_once.add_argument("--text", type=str, default=None, help="Skip mic; text → agent")
    p_once.add_argument("--file", type=str, default=None, help="Load WAV (Realtime pending)")
    p_once.set_defaults(func=cmd_once)

    p_loop = sub.add_parser("loop", help="Typed agent loop (use --text-loop)")
    _add_backend_flags(p_loop)
    _add_log_flag(p_loop)
    p_loop.add_argument(
        "--text-loop",
        action="store_true",
        help="Type text turns (required until Realtime)",
    )
    p_loop.add_argument("--duration", type=float, default=4.0, help="Unused until Realtime")
    p_loop.add_argument("--auto-listen", action="store_true", help="Unused until Realtime")
    p_loop.set_defaults(func=cmd_loop)

    p_record = sub.add_parser("record", help="Record the mic to a WAV file")
    p_record.add_argument("--seconds", type=float, default=6.0, help="Seconds to record")
    p_record.add_argument("--out", default="recordings/test.wav", help="Output WAV path")
    p_record.set_defaults(func=cmd_record)

    def _add_eyes_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--seconds", type=float, default=36.0, help="Demo length")
        p.add_argument("--scale", type=int, default=2, help="Laptop window scale")
        p.add_argument(
            "--backend",
            choices=("laptop", "esp32"),
            default="laptop",
            help="Display adapter",
        )
        p.add_argument("--headless", action="store_true", help="No window (tests)")
        p.set_defaults(func=cmd_eyes)

    p_eyes = sub.add_parser("eyes", help="ST7789 eye demo on the Mac simulator")
    _add_eyes_flags(p_eyes)

    p_display = sub.add_parser("display", help="LCD helpers")
    display_sub = p_display.add_subparsers(dest="display_command", required=True)
    p_display_demo = display_sub.add_parser("demo", help="Same as `robot eyes`")
    _add_eyes_flags(p_display_demo)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    code = args.func(args)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
