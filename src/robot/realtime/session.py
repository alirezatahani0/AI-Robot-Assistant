"""One-shot OpenAI Realtime turn: BOOT → connect → live VAD → respond → close.

Cost posture:
- Do not open a WebSocket until BOOT / Enter.
- Stream mic live with server VAD (no fixed 5s buffer-then-send).
- One Response, then close the socket immediately.
- No input transcription (extra bill).
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Iterator, Protocol

import numpy as np
import sounddevice as sd
from openai import OpenAI

from robot.device.base import AudioChunk, DeviceError, Microphone
from robot.device.laptop import _default_input_device_id
from robot.realtime.audio import (
    REALTIME_RATE,
    b64_to_pcm16,
    chunk_to_realtime_pcm16,
    float_to_pcm16,
    iter_pcm_b64_chunks,
    pcm16_to_b64,
    realtime_pcm16_to_host_chunk,
    resample_mono,
)

# Cheapest current Realtime speech model.
DEFAULT_MODEL = "gpt-realtime-2.1-mini"
DEFAULT_VOICE = "marin"
DEFAULT_INSTRUCTIONS = (
    "You are a friendly desk robot. Reply in one or two short spoken sentences. "
    "Prefer the user's language. Do not narrate tools or JSON."
)
DEFAULT_CLOSE_TIMEOUT_SEC = 15.0
DEFAULT_RESPONSE_TIMEOUT_SEC = 45.0
DEFAULT_NO_SPEECH_SEC = 8.0
DEFAULT_MAX_TURN_SEC = 20.0
DEFAULT_SILENCE_MS = 600


class RealtimeError(DeviceError):
    """Realtime session / API failure."""


@dataclass
class RealtimeUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    input_audio_tokens: int = 0
    output_audio_tokens: int = 0
    cached_tokens: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class RealtimeTurnResult:
    reply_audio: AudioChunk
    transcript: str
    usage: RealtimeUsage
    model: str
    skipped: bool = False
    reason: str | None = None


class _EventConn(Protocol):
    def send(self, event: Any) -> None: ...

    def __iter__(self) -> Iterator[Any]: ...

    @property
    def session(self) -> Any: ...

    @property
    def input_audio_buffer(self) -> Any: ...

    @property
    def response(self) -> Any: ...


def _require_api_key() -> str:
    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise RealtimeError(
            "OPENAI_API_KEY is not set. Add it to .env then run with "
            "`uv run --env-file .env robot …`."
        )
    return key


def _resolve_model(model: str | None) -> str:
    return model or os.environ.get("ROBOT_REALTIME_MODEL", "").strip() or DEFAULT_MODEL


def _resolve_voice(voice: str | None) -> str:
    return voice or os.environ.get("ROBOT_REALTIME_VOICE", "").strip() or DEFAULT_VOICE


def _resolve_instructions(instructions: str | None) -> str:
    if instructions is not None:
        return instructions
    return os.environ.get("ROBOT_REALTIME_INSTRUCTIONS", "").strip() or DEFAULT_INSTRUCTIONS


def _session_config_live(*, model: str, voice: str, instructions: str) -> dict[str, Any]:
    """Live BOOT turn: server VAD ends the utterance and creates one response."""
    silence_ms = int(os.environ.get("ROBOT_REALTIME_SILENCE_MS", DEFAULT_SILENCE_MS))
    return {
        "type": "realtime",
        "model": model,
        "output_modalities": ["audio"],
        "instructions": instructions,
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": REALTIME_RATE},
                "turn_detection": {
                    "type": "server_vad",
                    "create_response": True,
                    "interrupt_response": False,
                    "silence_duration_ms": silence_ms,
                },
            },
            "output": {
                "format": {"type": "audio/pcm", "rate": REALTIME_RATE},
                "voice": voice,
            },
        },
    }


def _session_config_file(*, model: str, voice: str, instructions: str) -> dict[str, Any]:
    """Pre-recorded ``--file`` path: manual commit + response.create."""
    return {
        "type": "realtime",
        "model": model,
        "output_modalities": ["audio"],
        "instructions": instructions,
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": REALTIME_RATE},
                "turn_detection": None,
            },
            "output": {
                "format": {"type": "audio/pcm", "rate": REALTIME_RATE},
                "voice": voice,
            },
        },
    }


def _event_type(event: Any) -> str:
    return str(getattr(event, "type", "") or "")


def _event_delta_audio(event: Any) -> bytes:
    delta = getattr(event, "delta", None)
    if not delta:
        return b""
    return b64_to_pcm16(str(delta))


def _parse_usage(event: Any) -> RealtimeUsage:
    response = getattr(event, "response", None)
    usage = getattr(response, "usage", None) if response is not None else None
    if usage is None:
        return RealtimeUsage()
    raw = usage.model_dump() if hasattr(usage, "model_dump") else dict(usage) if isinstance(usage, dict) else {}
    details_in = getattr(usage, "input_token_details", None) or raw.get("input_token_details") or {}
    details_out = getattr(usage, "output_token_details", None) or raw.get("output_token_details") or {}
    if hasattr(details_in, "model_dump"):
        details_in = details_in.model_dump()
    if hasattr(details_out, "model_dump"):
        details_out = details_out.model_dump()
    return RealtimeUsage(
        input_tokens=int(getattr(usage, "input_tokens", 0) or raw.get("input_tokens") or 0),
        output_tokens=int(getattr(usage, "output_tokens", 0) or raw.get("output_tokens") or 0),
        total_tokens=int(getattr(usage, "total_tokens", 0) or raw.get("total_tokens") or 0),
        input_audio_tokens=int((details_in or {}).get("audio_tokens") or 0),
        output_audio_tokens=int((details_out or {}).get("audio_tokens") or 0),
        cached_tokens=int((details_in or {}).get("cached_tokens") or 0),
        raw=raw if isinstance(raw, dict) else {},
    )


def _extract_transcript(event: Any) -> str:
    response = getattr(event, "response", None)
    output = getattr(response, "output", None) if response is not None else None
    if not output:
        return ""
    parts: list[str] = []
    for item in output:
        content = getattr(item, "content", None) or []
        for part in content:
            for attr in ("transcript", "text"):
                val = getattr(part, attr, None)
                if isinstance(val, str) and val.strip():
                    parts.append(val.strip())
    return " ".join(parts).strip()


def _try_session_close(conn: _EventConn) -> None:
    try:
        conn.send({"type": "session.close"})
    except Exception:  # noqa: BLE001
        pass


def _empty_result(*, model: str, reason: str) -> RealtimeTurnResult:
    return RealtimeTurnResult(
        reply_audio=AudioChunk(samples=np.zeros(0, dtype=np.float32), sample_rate=16_000),
        transcript="",
        usage=RealtimeUsage(),
        model=model,
        skipped=True,
        reason=reason,
    )


def _finalize(
    *,
    model_name: str,
    audio_parts: list[bytes],
    transcript_parts: list[str],
    usage: RealtimeUsage,
    saw_response_done: bool,
    error_message: str | None,
) -> RealtimeTurnResult:
    if error_message and not audio_parts:
        raise RealtimeError(error_message)
    if not saw_response_done and not audio_parts:
        raise RealtimeError(error_message or "Realtime ended without response.done")

    reply = realtime_pcm16_to_host_chunk(b"".join(audio_parts))
    transcript = "".join(transcript_parts).strip()
    print(
        f"Realtime: done tokens in={usage.input_tokens} out={usage.output_tokens} "
        f"audio_in={usage.input_audio_tokens} audio_out={usage.output_audio_tokens} "
        f"cached={usage.cached_tokens} reply={reply.duration_sec:.2f}s",
        flush=True,
    )
    if transcript:
        print(f"Realtime transcript: {transcript}", flush=True)
    return RealtimeTurnResult(
        reply_audio=reply,
        transcript=transcript,
        usage=usage,
        model=model_name,
        skipped=False,
        reason=error_message,
    )


def _append_pcm16(conn: Any, pcm: bytes, *, send_lock: threading.Lock, stats: dict[str, float | int]) -> None:
    if len(pcm) < 2:
        return
    step = 4800  # ~100 ms @ 24 kHz mono int16
    with send_lock:
        for off in range(0, len(pcm), step):
            piece = pcm[off : off + step]
            if len(piece) & 1:
                piece = piece[:-1]
            if not piece:
                continue
            conn.input_audio_buffer.append(audio=pcm16_to_b64(piece))
            stats["bytes"] = int(stats["bytes"]) + len(piece)


def _mic_stream_until(
    stop: threading.Event,
    on_pcm24: Callable[[bytes], None],
    *,
    stats: dict[str, float | int],
) -> None:
    """Capture laptop mic and push 24 kHz PCM until ``stop`` is set."""
    device_id = int(os.environ.get("ROBOT_MIC_DEVICE", "-1"))
    if device_id < 0:
        device_id = _default_input_device_id()
    try:
        info = sd.query_devices(device_id, "input")
        native_rate = int(info.get("default_samplerate") or 44100)
    except Exception:  # noqa: BLE001
        native_rate = 44100
        device_id = None  # type: ignore[assignment]

    block_frames = max(1, int(0.05 * native_rate))  # 50 ms
    print(f"Mic live: device={device_id!r} rate={native_rate}", flush=True)
    try:
        with sd.InputStream(
            device=device_id,
            samplerate=native_rate,
            channels=1,
            dtype="float32",
            blocksize=block_frames,
        ) as stream:
            while not stop.is_set():
                block, overflowed = stream.read(block_frames)
                if overflowed:
                    print("Mic: overflow", flush=True)
                samples = np.asarray(block, dtype=np.float32).reshape(-1)
                if not samples.size:
                    continue
                peak = float(np.max(np.abs(samples)))
                stats["peak"] = max(float(stats["peak"]), peak)
                pcm = float_to_pcm16(resample_mono(samples, native_rate, REALTIME_RATE))
                on_pcm24(pcm)
    except Exception as exc:  # noqa: BLE001
        stats["error"] = str(exc)
        print(f"Mic live error: {exc}", flush=True)


def run_oneshot_turn(
    user_audio: AudioChunk,
    *,
    model: str | None = None,
    voice: str | None = None,
    instructions: str | None = None,
    client: OpenAI | None = None,
    response_timeout_sec: float = DEFAULT_RESPONSE_TIMEOUT_SEC,
    close_timeout_sec: float = DEFAULT_CLOSE_TIMEOUT_SEC,  # noqa: ARG001
) -> RealtimeTurnResult:
    """Pre-recorded ``--file`` helper (not the BOOT path)."""
    model_name = _resolve_model(model)
    if user_audio.is_empty:
        return _empty_result(model=model_name, reason="No speech detected (silence or empty audio).")

    voice_name = _resolve_voice(voice)
    instr = _resolve_instructions(instructions)
    response_timeout_sec = float(
        os.environ.get("ROBOT_REALTIME_RESPONSE_TIMEOUT", response_timeout_sec)
    )
    _require_api_key()
    openai_client = client or OpenAI()

    pcm = chunk_to_realtime_pcm16(user_audio)
    if len(pcm) < 2:
        return _empty_result(model=model_name, reason="Audio too short after resample.")

    print(
        f"Realtime: connect model={model_name} (file upload) "
        f"input={user_audio.duration_sec:.2f}s → close after one response",
        flush=True,
    )

    try:
        with openai_client.realtime.connect(model=model_name) as conn:
            conn.session.update(
                session=_session_config_file(model=model_name, voice=voice_name, instructions=instr)
            )
            for b64 in iter_pcm_b64_chunks(pcm):
                conn.input_audio_buffer.append(audio=b64)
            conn.input_audio_buffer.commit()
            conn.response.create()

            audio_parts: list[bytes] = []
            transcript_parts: list[str] = []
            usage = RealtimeUsage()
            saw_done = False
            err: str | None = None
            deadline = time.monotonic() + response_timeout_sec
            for event in conn:
                et = _event_type(event)
                if et == "error":
                    e = getattr(event, "error", None)
                    err = getattr(e, "message", None) or str(e or event)
                    break
                if et in {"response.output_audio.delta", "response.audio.delta"}:
                    piece = _event_delta_audio(event)
                    if piece:
                        audio_parts.append(piece)
                elif et in {
                    "response.output_audio_transcript.delta",
                    "response.audio_transcript.delta",
                }:
                    delta = getattr(event, "delta", None)
                    if isinstance(delta, str) and delta:
                        transcript_parts.append(delta)
                elif et == "response.done":
                    saw_done = True
                    usage = _parse_usage(event)
                    status = getattr(getattr(event, "response", None), "status", None)
                    if status and status != "completed":
                        err = f"Realtime response status={status}"
                    else:
                        tx = _extract_transcript(event)
                        if tx and not transcript_parts:
                            transcript_parts.append(tx)
                    _try_session_close(conn)
                    break
                elif time.monotonic() > deadline:
                    err = f"Timed out waiting for response.done ({response_timeout_sec:g}s)"
                    _try_session_close(conn)
                    break
    except RealtimeError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RealtimeError(f"Realtime turn failed: {exc}") from exc

    return _finalize(
        model_name=model_name,
        audio_parts=audio_parts,
        transcript_parts=transcript_parts,
        usage=usage,
        saw_response_done=saw_done,
        error_message=err,
    )


def run_oneshot_listen(
    microphone: Microphone,
    *,
    duration_sec: float | None = None,
    model: str | None = None,
    voice: str | None = None,
    instructions: str | None = None,
    client: OpenAI | None = None,
    response_timeout_sec: float = DEFAULT_RESPONSE_TIMEOUT_SEC,
    close_timeout_sec: float = DEFAULT_CLOSE_TIMEOUT_SEC,  # noqa: ARG001
    on_phase: Callable[[str], None] | None = None,
) -> RealtimeTurnResult:
    """Live BOOT path: connect → stream mic with server VAD → one reply → close.

    ``duration_sec`` is only a safety ceiling (max turn length), not a fixed
    record-then-send window. Speech end is detected by server VAD.

    ``on_phase`` is called with ``listen`` / ``think`` for ESP face updates.
    """
    del microphone  # live capture uses PortAudio directly for a stoppable stream

    def _phase(name: str) -> None:
        if on_phase is not None:
            try:
                on_phase(name)
            except Exception as exc:  # noqa: BLE001
                print(f"Realtime phase '{name}' hook failed: {exc}", flush=True)
    model_name = _resolve_model(model)
    voice_name = _resolve_voice(voice)
    instr = _resolve_instructions(instructions)
    response_timeout_sec = float(
        os.environ.get("ROBOT_REALTIME_RESPONSE_TIMEOUT", response_timeout_sec)
    )
    no_speech_sec = float(os.environ.get("ROBOT_REALTIME_NO_SPEECH_SEC", DEFAULT_NO_SPEECH_SEC))
    max_turn_sec = float(
        duration_sec
        if duration_sec is not None
        else os.environ.get("ROBOT_REALTIME_MAX_TURN_SEC", DEFAULT_MAX_TURN_SEC)
    )
    _require_api_key()
    openai_client = client or OpenAI()

    print(
        f"Realtime: connect model={model_name} voice={voice_name} "
        f"(server_vad, max {max_turn_sec:g}s) → close after one response",
        flush=True,
    )

    stop_mic = threading.Event()
    send_lock = threading.Lock()
    stats: dict[str, float | int | str] = {"bytes": 0, "peak": 0.0}
    mic_thread: threading.Thread | None = None

    audio_parts: list[bytes] = []
    transcript_parts: list[str] = []
    usage = RealtimeUsage()
    saw_done = False
    err: str | None = None
    heard_speech = False

    try:
        with openai_client.realtime.connect(model=model_name) as conn:
            conn.session.update(
                session=_session_config_live(model=model_name, voice=voice_name, instructions=instr)
            )
            print("Realtime: connected — speak now (VAD ends your turn)", flush=True)
            _phase("listen")

            def _on_pcm(pcm: bytes) -> None:
                if stop_mic.is_set():
                    return
                _append_pcm16(conn, pcm, send_lock=send_lock, stats=stats)

            mic_thread = threading.Thread(
                target=_mic_stream_until,
                args=(stop_mic, _on_pcm),
                kwargs={"stats": stats},
                name="realtime-mic",
                daemon=True,
            )
            mic_thread.start()

            started = time.monotonic()
            deadline = started + max(max_turn_sec, response_timeout_sec)
            thinking = False

            for event in conn:
                et = _event_type(event)
                now = time.monotonic()

                if et == "error":
                    e = getattr(event, "error", None)
                    err = getattr(e, "message", None) or str(e or event)
                    break

                if et == "input_audio_buffer.speech_started":
                    heard_speech = True
                    print("Realtime: speech detected", flush=True)
                    continue

                if et == "input_audio_buffer.speech_stopped":
                    print("Realtime: speech ended — waiting for reply", flush=True)
                    # Stop sending more mic audio; VAD will create the response.
                    stop_mic.set()
                    if not thinking:
                        thinking = True
                        _phase("think")
                    continue

                if et == "response.created":
                    stop_mic.set()
                    if not thinking:
                        thinking = True
                        _phase("think")
                    continue

                if et in {"response.output_audio.delta", "response.audio.delta"}:
                    piece = _event_delta_audio(event)
                    if piece:
                        audio_parts.append(piece)
                    continue

                if et in {
                    "response.output_audio_transcript.delta",
                    "response.audio_transcript.delta",
                }:
                    delta = getattr(event, "delta", None)
                    if isinstance(delta, str) and delta:
                        transcript_parts.append(delta)
                    continue

                if et == "response.done":
                    saw_done = True
                    usage = _parse_usage(event)
                    status = getattr(getattr(event, "response", None), "status", None)
                    if status and status != "completed":
                        err = f"Realtime response status={status}"
                    else:
                        tx = _extract_transcript(event)
                        if tx and not transcript_parts:
                            transcript_parts.append(tx)
                    stop_mic.set()
                    _try_session_close(conn)
                    break

                if et == "session.closed":
                    break

                if not heard_speech and (now - started) >= no_speech_sec:
                    err = None
                    stop_mic.set()
                    _try_session_close(conn)
                    break

                if now > deadline:
                    err = f"Timed out waiting for Realtime response ({max_turn_sec:g}s)"
                    stop_mic.set()
                    _try_session_close(conn)
                    break
    except RealtimeError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RealtimeError(f"Realtime turn failed: {exc}") from exc
    finally:
        stop_mic.set()
        if mic_thread is not None:
            mic_thread.join(timeout=2.0)

    if stats.get("error"):
        raise RealtimeError(f"Microphone failed: {stats['error']}")

    if not saw_done and not audio_parts:
        if not heard_speech or float(stats.get("peak", 0.0)) < 1e-4:
            return _empty_result(
                model=model_name,
                reason="No speech detected before timeout — press BOOT and speak.",
            )
        raise RealtimeError(err or "Realtime ended without response.done")

    return _finalize(
        model_name=model_name,
        audio_parts=audio_parts,
        transcript_parts=transcript_parts,
        usage=usage,
        saw_response_done=saw_done,
        error_message=err,
    )
