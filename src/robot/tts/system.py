"""Local TTS via OS tools — no API key.

Order of preference:
1. macOS `say`
2. `espeak-ng` / `espeak` (Linux / Homebrew)
3. Optional OpenAI TTS if OPENAI_API_KEY is set (documented fallback only)
"""

from __future__ import annotations

import os
import platform
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from robot.device.base import AudioChunk
from robot.tts.base import TextToSpeech, TtsError


class SystemTTS(TextToSpeech):
    def __init__(self, voice: str | None = None) -> None:
        self.voice = voice or os.environ.get("ROBOT_TTS_VOICE")
        self._backend = self._detect_backend()

    def _detect_backend(self) -> str:
        forced = os.environ.get("ROBOT_TTS_BACKEND", "").strip().lower()
        if forced:
            return forced

        if platform.system() == "Darwin" and shutil.which("say"):
            return "say"
        if shutil.which("espeak-ng"):
            return "espeak-ng"
        if shutil.which("espeak"):
            return "espeak"
        if os.environ.get("OPENAI_API_KEY"):
            return "openai"
        return "none"

    def speak(self, text: str) -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            raise TtsError("Nothing to speak (empty text).")

        backend = self._backend
        if backend == "say":
            self._say(cleaned)
        elif backend in {"espeak-ng", "espeak"}:
            self._espeak(cleaned, backend)
        elif backend == "openai":
            self._openai(cleaned)
        else:
            raise TtsError(
                "No local TTS backend found. On macOS, `say` is built-in. "
                "On Linux, install espeak-ng (`brew install espeak` / "
                "`apt install espeak-ng`). Or set OPENAI_API_KEY for cloud TTS."
            )

    def synthesize(self, text: str, sample_rate: int = 16_000) -> AudioChunk:
        """Render speech to mono float32 PCM (for ESP32 / LaptopSpeaker.play)."""
        cleaned = (text or "").strip()
        if not cleaned:
            raise TtsError("Nothing to speak (empty text).")

        backend = self._backend
        if backend == "say":
            return self._say_to_pcm(cleaned, sample_rate)
        if backend in {"espeak-ng", "espeak"}:
            return self._espeak_to_pcm(cleaned, backend, sample_rate)
        raise TtsError(
            f"synthesize() is not supported for TTS backend '{backend}'. "
            "Use macOS `say` or espeak-ng."
        )

    def _say(self, text: str) -> None:
        cmd = ["say"]
        if self.voice:
            cmd.extend(["-v", self.voice])
        cmd.append(text)
        self._run(cmd, "macOS say")

    def _say_to_pcm(self, text: str, sample_rate: int) -> AudioChunk:
        """Native-rate AIFF → filtered 16 kHz WAV (cleaner than say@16k directly)."""
        aiff = Path(tempfile.mktemp(suffix=".aiff"))
        wav = Path(tempfile.mktemp(suffix=".wav"))
        try:
            cmd = ["say", "-o", str(aiff)]
            if self.voice:
                cmd.extend(["-v", self.voice])
            cmd.append(text)
            self._run(cmd, "macOS say (aiff)")
            if shutil.which("afconvert"):
                self._run(
                    [
                        "afconvert",
                        "-f",
                        "WAVE",
                        "-d",
                        f"LEI16@{sample_rate}",
                        str(aiff),
                        str(wav),
                    ],
                    "afconvert",
                )
            else:
                # Fallback: say directly to WAVE @ target rate.
                self._run(
                    [
                        "say",
                        "-o",
                        str(wav),
                        "--file-format=WAVE",
                        f"--data-format=LEI16@{sample_rate}",
                        *([] if not self.voice else ["-v", self.voice]),
                        text,
                    ],
                    "macOS say (wav)",
                )
            return _wav_path_to_chunk(wav, sample_rate)
        finally:
            aiff.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)

    def _espeak_to_pcm(self, text: str, binary: str, sample_rate: int) -> AudioChunk:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            path = Path(tmp.name)
        try:
            cmd = [binary, "-w", str(path), "-s", "160"]
            if self.voice:
                cmd.extend(["-v", self.voice])
            cmd.append(text)
            self._run(cmd, binary)
            return _wav_path_to_chunk(path, sample_rate)
        finally:
            path.unlink(missing_ok=True)

    def _espeak(self, text: str, binary: str) -> None:
        cmd = [binary]
        if self.voice:
            cmd.extend(["-v", self.voice])
        cmd.append(text)
        self._run(cmd, binary)

    def _openai(self, text: str) -> None:
        """Optional paid fallback — only used when OPENAI_API_KEY is set."""
        try:
            import urllib.request
            import json
        except ImportError as exc:  # pragma: no cover
            raise TtsError("urllib unavailable for OpenAI TTS") from exc

        api_key = os.environ["OPENAI_API_KEY"]
        body = json.dumps(
            {
                "model": os.environ.get("ROBOT_OPENAI_TTS_MODEL", "gpt-4o-mini-tts"),
                "voice": self.voice or os.environ.get("ROBOT_OPENAI_TTS_VOICE", "alloy"),
                "input": text,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.openai.com/v1/audio/speech",
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                audio = resp.read()
        except Exception as exc:  # noqa: BLE001
            raise TtsError(
                f"OpenAI TTS failed: {exc}. Unset OPENAI_API_KEY to use local TTS."
            ) from exc

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp.write(audio)
            path = Path(tmp.name)

        try:
            # Prefer afplay (macOS) then ffplay.
            if shutil.which("afplay"):
                self._run(["afplay", str(path)], "afplay")
            elif shutil.which("ffplay"):
                self._run(
                    ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)],
                    "ffplay",
                )
            else:
                raise TtsError(
                    "OpenAI TTS returned audio but neither afplay nor ffplay "
                    "is available to play it."
                )
        finally:
            path.unlink(missing_ok=True)

    @staticmethod
    def _run(cmd: list[str], label: str) -> None:
        try:
            completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
        except OSError as exc:
            raise TtsError(f"{label} failed to start: {exc}") from exc
        if completed.returncode != 0:
            err = (completed.stderr or completed.stdout or "").strip()
            raise TtsError(f"{label} failed (exit {completed.returncode}): {err}")


def _wav_path_to_chunk(path: Path, target_rate: int) -> AudioChunk:
    try:
        with wave.open(str(path), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except wave.Error as exc:
        raise TtsError(f"Could not read TTS WAV: {exc}") from exc

    if width != 2:
        raise TtsError(f"Expected 16-bit TTS WAV, got sample width {width}")

    count = len(frames) // 2
    samples_i16 = struct.unpack("<" + "h" * count, frames)
    arr = np.asarray(samples_i16, dtype=np.float32).reshape(-1, channels).mean(axis=1)
    arr /= 32768.0

    if rate != target_rate and len(arr) > 1:
        # Linear resample — fine for short robot replies.
        duration = len(arr) / float(rate)
        new_n = max(1, int(round(duration * target_rate)))
        x_old = np.linspace(0.0, 1.0, num=len(arr), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=new_n, endpoint=False)
        arr = np.interp(x_new, x_old, arr).astype(np.float32)
        rate = target_rate

    return AudioChunk(samples=arr, sample_rate=rate)
