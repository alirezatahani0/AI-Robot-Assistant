"""PCM helpers for OpenAI Realtime (24 kHz) ↔ host/ESP (16 kHz)."""

from __future__ import annotations

import base64

import numpy as np

from robot.device.base import AudioChunk

REALTIME_RATE = 24_000
HOST_RATE = 16_000


def resample_mono(samples: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Linear resample float32 mono audio."""
    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    if src_rate == dst_rate or x.size == 0:
        return x.astype(np.float32, copy=False)
    duration = x.size / float(src_rate)
    new_n = max(1, int(round(duration * dst_rate)))
    x_old = np.linspace(0.0, 1.0, num=x.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=new_n, endpoint=False)
    return np.interp(x_new, x_old, x).astype(np.float32)


def float_to_pcm16(samples: np.ndarray) -> bytes:
    clipped = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    return np.round(clipped * 32767.0).astype("<i2").tobytes()


def pcm16_to_float(pcm: bytes) -> np.ndarray:
    if not pcm:
        return np.zeros(0, dtype=np.float32)
    data = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    return data


def pcm16_to_b64(pcm: bytes) -> str:
    return base64.b64encode(pcm).decode("ascii")


def b64_to_pcm16(data: str) -> bytes:
    return base64.b64decode(data)


def chunk_to_realtime_pcm16(chunk: AudioChunk) -> bytes:
    """Convert any mono float chunk to 24 kHz int16 PCM for Realtime append."""
    samples = resample_mono(chunk.samples, chunk.sample_rate, REALTIME_RATE)
    return float_to_pcm16(samples)


def realtime_pcm16_to_host_chunk(pcm: bytes, *, host_rate: int = HOST_RATE) -> AudioChunk:
    """Convert Realtime 24 kHz int16 PCM to host float AudioChunk (default 16 kHz)."""
    samples_24k = pcm16_to_float(pcm)
    samples = resample_mono(samples_24k, REALTIME_RATE, host_rate)
    return AudioChunk(samples=samples, sample_rate=host_rate)


def iter_pcm_b64_chunks(pcm: bytes, *, bytes_per_chunk: int = 4800) -> list[str]:
    """Split PCM into base64 chunks (~100 ms @ 24 kHz mono int16 = 4800 bytes)."""
    if bytes_per_chunk < 2:
        raise ValueError("bytes_per_chunk must be >= 2")
    # Keep even length so we never split a sample.
    step = bytes_per_chunk - (bytes_per_chunk % 2)
    out: list[str] = []
    for off in range(0, len(pcm), step):
        piece = pcm[off : off + step]
        if len(piece) & 1:
            piece = piece[:-1]
        if piece:
            out.append(pcm16_to_b64(piece))
    return out
