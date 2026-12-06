"""Text-to-speech contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod

from robot.device.base import AudioChunk


class TextToSpeech(ABC):
    @abstractmethod
    def speak(self, text: str) -> None:
        """Speak `text` aloud. Raises TtsError on hard failures."""

    def synthesize(self, text: str, sample_rate: int = 16_000) -> AudioChunk:
        """Return mono PCM for routing to an arbitrary Speaker.

        Default: subclasses that only implement `speak` raise.
        """
        raise TtsError(f"{type(self).__name__} does not support synthesize().")


class TtsError(RuntimeError):
    """TTS backend failure with a user-facing message."""
