"""Print-only TTS for headless CI / no-speaker environments."""

from __future__ import annotations

import numpy as np

from robot.device.base import AudioChunk
from robot.tts.base import TextToSpeech, TtsError


class MockTTS(TextToSpeech):
    def __init__(self) -> None:
        self.spoken: list[str] = []

    def speak(self, text: str) -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            raise TtsError("Nothing to speak (empty text).")
        self.spoken.append(cleaned)
        print(f"[mock-tts] {cleaned}")

    def synthesize(self, text: str, sample_rate: int = 16_000) -> AudioChunk:
        self.speak(text)
        # 100 ms of silence — enough for pipeline smoke tests.
        n = max(1, int(sample_rate * 0.1))
        return AudioChunk(samples=np.zeros(n, dtype=np.float32), sample_rate=sample_rate)
