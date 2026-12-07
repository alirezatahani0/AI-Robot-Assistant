"""One-shot OpenAI Realtime turn: connect → speak → respond → close.

Cost posture (docs):
- Connect only when a turn starts (BOOT / CLI).
- ``turn_detection: null`` so we manually commit + ``response.create`` once.
- No input transcription (extra bill).
- Close the socket immediately after ``response.done``.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Iterator, Protocol

import numpy as np
from openai import OpenAI

from robot.device.base import AudioChunk, DeviceError, Microphone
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

# Cheapest current Realtime speech model (audio ~$10/$20 per 1M vs $32/$64 on full).
DEFAULT_MODEL = "gpt-realtime-2.1-mini"
DEFAULT_VOICE = "marin"
DEFAULT_INSTRUCTIONS = (
    "You are a friendly desk robot. Reply in one or two short spoken sentences. "
    "Prefer the user's language. Do not narrate tools or JSON."
)
DEFAULT_CLOSE_TIMEOUT_SEC = 15.0
DEFAULT_RESPONSE_TIMEOUT_SEC = 45.0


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


def _session_config(*, model: str, voice: str, instructions: str) -> dict[str, Any]:
    # PTT / BOOT: disable server VAD so we fire exactly one Response.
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
    """Best-effort assistant transcript from response.done output items."""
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
    """Prefer graceful session.close when the server supports it."""
    try:
        conn.send({"type": "session.close"})
    except Exception:  # noqa: BLE001 — older servers / strict typed send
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


def _collect_response(
    conn: _EventConn,
    *,
    response_timeout_sec: float,
) -> tuple[list[bytes], list[str], RealtimeUsage, bool, str | None]:
    audio_parts: list[bytes] = []
    transcript_parts: list[str] = []
    usage = RealtimeUsage()
    saw_response_done = False
    error_message: str | None = None
    deadline = time.monotonic() + response_timeout_sec

    for event in conn:
        et = _event_type(event)
        if et == "error":
            err = getattr(event, "error", None)
            error_message = getattr(err, "message", None) or str(err or event)
            break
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
            saw_response_done = True
            usage = _parse_usage(event)
            status = getattr(getattr(event, "response", None), "status", None)
            if status and status != "completed":
                details = getattr(getattr(event, "response", None), "status_details", None)
                msg = None
                if details is not None:
                    err = getattr(details, "error", None)
                    msg = getattr(err, "message", None) if err else getattr(details, "reason", None)
                error_message = msg or f"Realtime response status={status}"
            else:
                done_tx = _extract_transcript(event)
                if done_tx and not transcript_parts:
                    transcript_parts.append(done_tx)
            _try_session_close(conn)
            break
        if et == "session.closed":
            break
        if time.monotonic() > deadline:
            error_message = f"Timed out waiting for response.done ({response_timeout_sec:g}s)"
            _try_session_close(conn)
            break

    return audio_parts, transcript_parts, usage, saw_response_done, error_message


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
    """Connect, upload a pre-recorded chunk, one response, close (for ``--file``)."""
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
        f"Realtime: connect model={model_name} voice={voice_name} "
        f"input={user_audio.duration_sec:.2f}s (pre-recorded) → close after one response",
        flush=True,
    )

    try:
        with openai_client.realtime.connect(model=model_name) as conn:
            conn.session.update(session=_session_config(model=model_name, voice=voice_name, instructions=instr))
            for b64 in iter_pcm_b64_chunks(pcm):
                conn.input_audio_buffer.append(audio=b64)
            conn.input_audio_buffer.commit()
            conn.response.create()
            audio_parts, transcript_parts, usage, saw_done, err = _collect_response(
                conn, response_timeout_sec=response_timeout_sec
            )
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
    duration_sec: float = 5.0,
    model: str | None = None,
    voice: str | None = None,
    instructions: str | None = None,
    client: OpenAI | None = None,
    response_timeout_sec: float = DEFAULT_RESPONSE_TIMEOUT_SEC,
    close_timeout_sec: float = DEFAULT_CLOSE_TIMEOUT_SEC,  # noqa: ARG001
) -> RealtimeTurnResult:
    """BOOT/CLI path: open Realtime first, stream mic audio, one response, close."""
    model_name = _resolve_model(model)
    voice_name = _resolve_voice(voice)
    instr = _resolve_instructions(instructions)
    response_timeout_sec = float(
        os.environ.get("ROBOT_REALTIME_RESPONSE_TIMEOUT", response_timeout_sec)
    )
    _require_api_key()
    openai_client = client or OpenAI()

    appended = {"bytes": 0, "peak": 0.0}

    def _append_block(conn: Any, chunk: AudioChunk) -> None:
        if chunk.is_empty:
            return
        peak = float(np.max(np.abs(chunk.samples))) if chunk.samples.size else 0.0
        appended["peak"] = max(float(appended["peak"]), peak)
        samples_24k = resample_mono(chunk.samples, chunk.sample_rate, REALTIME_RATE)
        pcm = float_to_pcm16(samples_24k)
        if len(pcm) < 2:
            return
        # Keep chunks modest (~100 ms @ 24 kHz mono int16 = 4800 bytes).
        step = 4800
        for off in range(0, len(pcm), step):
            piece = pcm[off : off + step]
            if len(piece) & 1:
                piece = piece[:-1]
            if piece:
                conn.input_audio_buffer.append(audio=pcm16_to_b64(piece))
                appended["bytes"] += len(piece)

    print(
        f"Realtime: connect model={model_name} voice={voice_name} "
        f"then listen {duration_sec:g}s → close after one response",
        flush=True,
    )

    try:
        with openai_client.realtime.connect(model=model_name) as conn:
            conn.session.update(session=_session_config(model=model_name, voice=voice_name, instructions=instr))
            print("Realtime: connected — speak now", flush=True)

            stream_fn: Callable[..., AudioChunk] | None = getattr(microphone, "record_streaming", None)
            if stream_fn is not None:
                captured = stream_fn(
                    duration_sec,
                    sample_rate=16_000,
                    block_sec=0.1,
                    on_block=lambda block: _append_block(conn, block),
                )
            else:
                captured = microphone.record(duration_sec=duration_sec, sample_rate=16_000)
                _append_block(conn, captured)

            if captured.is_empty or float(appended["peak"]) < 1e-4 or int(appended["bytes"]) < 2:
                _try_session_close(conn)
                return _empty_result(
                    model=model_name,
                    reason="No speech detected (silence or empty audio).",
                )

            conn.input_audio_buffer.commit()
            conn.response.create()
            audio_parts, transcript_parts, usage, saw_done, err = _collect_response(
                conn, response_timeout_sec=response_timeout_sec
            )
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
