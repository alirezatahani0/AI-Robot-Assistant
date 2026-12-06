"""Speech-to-text contracts."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from robot.device.base import AudioChunk

# Whisper often hallucinates lone "!" / "." on silence — treat as empty.
_NON_SPEECH = re.compile(r"^[\W_0-9]+$", re.UNICODE)


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str | None = None

    @property
    def is_empty(self) -> bool:
        t = self.text.strip()
        return not t or bool(_NON_SPEECH.match(t))


class SpeechToText(ABC):
    @abstractmethod
    def transcribe(self, chunk: AudioChunk) -> Transcript:
        """Convert audio to text. Raises SttError on hard failures."""


class SttError(RuntimeError):
    """STT backend failure with a user-facing message."""
