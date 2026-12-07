"""Unit tests for Realtime PCM helpers (no network)."""

from __future__ import annotations

import numpy as np

from robot.device.base import AudioChunk
from robot.realtime.audio import (
    REALTIME_RATE,
    chunk_to_realtime_pcm16,
    iter_pcm_b64_chunks,
    pcm16_to_b64,
    pcm16_to_float,
    realtime_pcm16_to_host_chunk,
    resample_mono,
)


def test_resample_16k_to_24k_length() -> None:
    samples = np.linspace(-0.2, 0.2, 16_000, dtype=np.float32)
    out = resample_mono(samples, 16_000, REALTIME_RATE)
    assert abs(len(out) - REALTIME_RATE) <= 1


def test_chunk_roundtrip_roughly_preserves_duration() -> None:
    samples = np.sin(np.linspace(0, 20, 8_000, dtype=np.float32)) * 0.3
    chunk = AudioChunk(samples=samples, sample_rate=16_000)
    pcm = chunk_to_realtime_pcm16(chunk)
    back = realtime_pcm16_to_host_chunk(pcm, host_rate=16_000)
    assert abs(back.duration_sec - chunk.duration_sec) < 0.02


def test_b64_chunks_even() -> None:
    pcm = (np.arange(1000, dtype=np.int16)).astype("<i2").tobytes()
    chunks = iter_pcm_b64_chunks(pcm, bytes_per_chunk=100)
    assert chunks
    joined = b"".join(__import__("base64").b64decode(c) for c in chunks)
    assert len(joined) % 2 == 0
    assert pcm16_to_b64(pcm[:10])


def test_pcm16_to_float_empty() -> None:
    assert pcm16_to_float(b"").size == 0
