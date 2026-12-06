"""CLI entrypoint: laptop mic → STT (English) → agent → TTS."""

from __future__ import annotations

import argparse
import os
import sys
import time
import webbrowser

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
from robot.dictation import LiveDictation
from robot.display import run_eye_demo
from robot.live_view import LiveView
from robot.pipeline import VoicePipeline, load_wav_mono, save_wav_mono
from robot.stt import FasterWhisperSTT, MockSTT, SttError
from robot.stt.whisper_local import DEFAULT_MODEL
from robot.tts import MockTTS, SystemTTS, TtsError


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

    if args.stt == "mock":
        stt = MockSTT(canned=args.mock_text)
    else:
        stt = FasterWhisperSTT(model_size=args.whisper_model, language=args.language)
        print(
            f"STT: loading {args.whisper_model} ({args.language})…",
            flush=True,
        )
        stt.warmup()
        print("STT: ready", flush=True)

    if args.tts == "mock":
        tts = MockTTS()
    else:
        tts = SystemTTS(voice=args.voice)

    agent_kind = getattr(args, "agent", "stub")
    if agent_kind == "claude":
        agent = ClaudeAgent()
        print(f"Agent: Claude ({agent.model})", flush=True)
    else:
        agent = StubAgent()
        print("Agent: StubAgent", flush=True)

    return VoicePipeline(
        microphone=mic,
        speaker=speaker,
        stt=stt,
        tts=tts,
        agent=agent,
    )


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
    if inputs:
        for name in inputs:
            print(f"  - {name}")
    else:
        print("  (none — use --text or --file)")

    print(f"Output devices ({len(outputs)}):")
    if outputs:
        for name in outputs:
            print(f"  - {name}")
    else:
        print("  (none — SystemTTS may still use `say` / espeak-ng)")

    hint = speaker.speak_hint()
    print(f"Preferred local TTS: {hint or 'none detected'}")
    print(
        f"STT backend: {args.stt} (whisper model={args.whisper_model}, language={args.language})"
    )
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

    log.close()
    return 2 if result.skipped else 0


def cmd_loop(args: argparse.Namespace) -> int:
    pipeline = build_pipeline(args)
    log = ConversationLog(getattr(args, "log_file", None) or DEFAULT_LOG_PATH)
    use_ptt = (
        not args.text_loop
        and not getattr(args, "auto_listen", False)
        and isinstance(pipeline.speaker, Esp32Speaker)
    )
    print("Robot voice loop. Ctrl+C to quit.", flush=True)
    if args.text_loop:
        print("Mode: type text turns.\n", flush=True)
    elif use_ptt:
        print(
            f"Mode: press ESP BOOT → laptop mic {args.duration:g}s → agent → ESP speaker.\n",
            flush=True,
        )
    else:
        print("Mode: auto-listen each turn.\n", flush=True)

    try:
        while True:
            if args.text_loop:
                try:
                    user = input("You> ").strip()
                except EOFError:
                    print()
                    break
                if not user:
                    print("(empty input — type something or Ctrl+C to quit)", flush=True)
                    continue
                if user.lower() in {"quit", "exit", "q"}:
                    pipeline.speak("Goodbye!")
                    break
                result = pipeline.run_text_turn(user)
                log.record(result, source="text")
            else:
                if use_ptt:
                    assert isinstance(pipeline.speaker, Esp32Speaker)
                    print("Waiting for BOOT…", flush=True)
                    pipeline.speaker.wait_push_to_talk()
                    print("BOOT pressed.", flush=True)
                print(f"Listening for {args.duration:g}s — speak now…", flush=True)
                try:
                    chunk = pipeline.listen_once(duration_sec=args.duration)
                except DeviceError as exc:
                    print(f"Error: {exc}", file=sys.stderr, flush=True)
                    print("Tip: retry, check mic permissions, or pass --text-loop.", flush=True)
                    continue
                print(
                    f"Recorded {chunk.duration_sec:.1f}s — transcribing…",
                    flush=True,
                )
                result = pipeline.run_audio_turn(chunk)
                log.record(result, source="voice")
                print("Turn done. Waiting for next BOOT…", flush=True)

            if result.skipped:
                continue
            if result.reply_text.lower().rstrip("!") == "goodbye":
                break
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)
    except (SttError, TtsError) as exc:
        print(f"Fatal: {exc}", file=sys.stderr)
        log.close()
        return 1
    log.close()
    return 0


def _listen_status(snap) -> str:
    if snap.partial:
        return snap.partial
    if snap.listening:
        return "🎙 …"
    if snap.pending:
        return "⏳ …"
    return "…"


def cmd_listen(args: argparse.Namespace) -> int:
    """Mic → live Farsi text on screen. No agent, no TTS."""
    if args.stt == "mock":
        stt = MockSTT(canned=args.mock_text)
    else:
        print(
            f"Loading STT (model={args.whisper_model}, language={args.language})…",
            flush=True,
        )
        stt = FasterWhisperSTT(
            model_size=args.whisper_model,
            language=args.language,
            vad_filter=False,
        )
        try:
            stt.warmup()
        except SttError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    mic = LaptopMicrophone()
    session = LiveDictation(stt)

    view: LiveView | None = None
    if args.web:
        try:
            view = LiveView(port=args.port)
        except OSError as exc:
            print(f"Error: could not start live page on port {args.port}: {exc}", file=sys.stderr)
            return 1
        view.start()
        print(f"Live Persian text: {view.url}", flush=True)
        webbrowser.open(view.url)

    print("گوش می‌دهم — فارسی حرف بزن. برای پایان Ctrl+C را بزن.\n", flush=True)

    last_committed = ""
    heard_signal = False
    zero_sec = 0.0
    warned_muted = False
    try:
        for chunk in mic.iter_blocks(block_sec=0.1):
            if not heard_signal:
                if chunk.samples.size and float(abs(chunk.samples).max()) > 0.0:
                    heard_signal = True
                else:
                    zero_sec += chunk.duration_sec
                    # macOS feeds exact zeros when the host app lacks mic permission.
                    if zero_sec >= 2.0 and not warned_muted:
                        warned_muted = True
                        print(
                            "\nMicrophone is sending pure silence (all zeros). "
                            "macOS is blocking mic access for this terminal app.\n"
                            "Fix: System Settings → Privacy & Security → Microphone → "
                            "enable Cursor (or Terminal/iTerm), then fully quit and reopen it.",
                            file=sys.stderr,
                            flush=True,
                        )
            snap = session.feed(chunk)
            if snap.committed != last_committed:
                added = snap.committed
                if last_committed and snap.committed.startswith(last_committed):
                    added = snap.committed[len(last_committed) :].strip()
                if added:
                    sys.stdout.write("\033[2K\r" + added + "\n")
                    sys.stdout.flush()
                last_committed = snap.committed
            status = _listen_status(snap)
            sys.stdout.write("\033[2K\r" + status)
            sys.stdout.flush()
            if view:
                view.update(snap.committed, snap.partial or status)
    except DeviceError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    except SttError as exc:
        print(f"\nFatal: {exc}", file=sys.stderr)
        return 1

    if session.snapshot().pending or session.segmenter.in_speech:
        sys.stdout.write("\033[2K\rFinishing the last sentence…")
        sys.stdout.flush()
    final = session.finalize()
    sys.stdout.write("\n")
    print("---")
    print("متن نهایی (برای تایید):")
    print(final or "(چیزی شنیده نشد)")
    if view:
        view.finish(final)
        # Keep serving briefly so the page picks up the final text before exit.
        time.sleep(1.0)
        view.stop()
    return 0 if final else 2


def cmd_record(args: argparse.Namespace) -> int:
    """Mic → WAV file, so the same clip can be compared across STT models."""
    print(f"Recording {args.seconds:g}s — speak now…", flush=True)
    try:
        chunk = LaptopMicrophone().record(duration_sec=args.seconds)
    except DeviceError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if chunk.is_empty:
        print(
            "Microphone returned silence. Check System Settings → Privacy & Security → "
            "Microphone for this terminal app.",
            file=sys.stderr,
        )
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    save_wav_mono(chunk, args.out)
    print(f"Saved {args.out}")
    return 0


def cmd_transcribe(args: argparse.Namespace) -> int:
    """WAV file → text only. No agent, no TTS."""
    try:
        chunk = load_wav_mono(args.file)
    except DeviceError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.stt == "mock":
        stt = MockSTT(canned=args.mock_text)
    else:
        stt = FasterWhisperSTT(model_size=args.whisper_model, language=args.language)

    started = time.monotonic()
    try:
        transcript = stt.transcribe(chunk)
    except SttError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    elapsed = time.monotonic() - started

    print(f"[model={args.whisper_model} language={args.language} {elapsed:.1f}s]")
    print(transcript.text or "(empty)")
    return 0 if not transcript.is_empty else 2


def _add_backend_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--stt",
        choices=("whisper", "mock"),
        default="whisper",
        help="STT backend (default: local faster-whisper)",
    )
    parser.add_argument(
        "--whisper-model",
        default=os.environ.get("ROBOT_WHISPER_MODEL", DEFAULT_MODEL),
        help="faster-whisper model (default: base.en). Env: ROBOT_WHISPER_MODEL",
    )
    parser.add_argument(
        "--language",
        default=os.environ.get("ROBOT_LANGUAGE", "en"),
        help="STT language (default: en). Use auto to let Whisper guess. Env: ROBOT_LANGUAGE",
    )
    parser.add_argument(
        "--tts",
        choices=("system", "mock"),
        default="system",
        help="TTS backend (default: macOS say / espeak-ng)",
    )
    parser.add_argument("--voice", default=None, help="TTS voice name (backend-specific)")
    parser.add_argument(
        "--mock-text",
        default="hello robot",
        help="Canned transcript when --stt mock",
    )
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
        help="Where to play TTS (default: esp32). Env: ROBOT_SPEAKER",
    )
    parser.add_argument(
        "--esp-url",
        default=os.environ.get("ROBOT_ESP_URL") or os.environ.get("ROBOT_ESP_HOST"),
        help="ESP32 host for --speaker esp32 (e.g. 192.168.0.102). Env: ROBOT_ESP_URL",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="robot",
        description="Phase-1 robot host: mic → English STT → agent → TTS (ESP or laptop)",
    )
    _add_backend_flags(parser)

    sub = parser.add_subparsers(dest="command", required=True)

    # Backend flags also on subcommands so `robot once --tts mock` works.
    p_status = sub.add_parser("status", help="Show host + audio devices")
    _add_backend_flags(p_status)
    p_status.set_defaults(func=cmd_status)

    def _add_log_flag(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--log-file",
            default=os.environ.get("ROBOT_LOG_FILE", str(DEFAULT_LOG_PATH)),
            help="Append You/STT/Agent turns as JSONL (default: logs/conversation.jsonl)",
        )

    p_once = sub.add_parser("once", help="Single listen→reply→speak turn")
    _add_backend_flags(p_once)
    _add_log_flag(p_once)
    p_once.add_argument("--duration", type=float, default=4.0, help="Mic seconds")
    p_once.add_argument("--text", type=str, default=None, help="Skip mic; use this text")
    p_once.add_argument("--file", type=str, default=None, help="Transcribe this WAV instead of mic")
    p_once.set_defaults(func=cmd_once)

    p_loop = sub.add_parser("loop", help="Repeated turns until quit")
    _add_backend_flags(p_loop)
    _add_log_flag(p_loop)
    p_loop.add_argument("--duration", type=float, default=4.0, help="Mic seconds per turn")
    p_loop.add_argument(
        "--text-loop",
        action="store_true",
        help="Type text instead of using the mic (good for headless)",
    )
    p_loop.add_argument(
        "--auto-listen",
        action="store_true",
        help="Listen every turn without waiting for ESP BOOT (default is BOOT push-to-talk)",
    )
    p_loop.set_defaults(func=cmd_loop)

    p_listen = sub.add_parser(
        "listen",
        help="Live mic dictation — print text as you speak, no agent",
    )
    _add_backend_flags(p_listen)
    p_listen.add_argument(
        "--web",
        action="store_true",
        help="Also show the live text in a browser page (terminals can't render Persian RTL)",
    )
    p_listen.add_argument("--port", type=int, default=8765, help="Port for --web (default 8765)")
    p_listen.set_defaults(func=cmd_listen)

    p_record = sub.add_parser("record", help="Record the mic to a WAV file")
    p_record.add_argument("--seconds", type=float, default=6.0, help="Seconds to record")
    p_record.add_argument("--out", default="recordings/test.wav", help="Output WAV path")
    p_record.set_defaults(func=cmd_record)

    p_transcribe = sub.add_parser("transcribe", help="Transcribe a WAV file to text (no agent)")
    _add_backend_flags(p_transcribe)
    p_transcribe.add_argument("file", help="WAV file to transcribe")
    p_transcribe.set_defaults(func=cmd_transcribe)

    def _add_eyes_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--seconds",
            type=float,
            default=36.0,
            help="How long to run the eye demo (default 36)",
        )
        p.add_argument(
            "--scale",
            type=int,
            default=2,
            help="Window scale factor for the laptop simulator (default 2)",
        )
        p.add_argument(
            "--backend",
            choices=("laptop", "esp32"),
            default="laptop",
            help="Display adapter (default: laptop pygame window)",
        )
        p.add_argument(
            "--headless",
            action="store_true",
            help="Run without opening a window (framebuffer only; for tests)",
        )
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
