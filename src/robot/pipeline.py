"""Host audio helpers + text agent + OpenAI Realtime one-shot voice turns."""

from __future__ import annotations

import time
from dataclasses import dataclass

from robot.agent.base import Agent, AgentReply
from robot.device.base import AudioChunk, DeviceError, Microphone, Speaker
from robot.device.esp32 import Esp32Speaker
from robot.price_display import split_price_tag
from robot.realtime import RealtimeError, run_oneshot_listen, run_oneshot_turn


@dataclass
class TurnResult:
    user_text: str
    reply_text: str
    skipped: bool = False
    reason: str | None = None


class VoicePipeline:
    """Mic/speaker I/O + text agent + Realtime one-shot voice."""

    def __init__(
        self,
        microphone: Microphone,
        speaker: Speaker,
        agent: Agent,
    ) -> None:
        self.microphone = microphone
        self.speaker = speaker
        self.agent = agent

    def listen_once(self, duration_sec: float = 4.0, sample_rate: int = 16_000) -> AudioChunk:
        return self.microphone.record(duration_sec=duration_sec, sample_rate=sample_rate)

    def wait_for_boot(self) -> None:
        """Block until ESP BOOT arms /ptt. Does not open Realtime."""
        if isinstance(self.speaker, Esp32Speaker):
            print(
                f"Idle: waiting for BOOT on {self.speaker.host} "
                "(no Realtime connection open) …",
                flush=True,
            )
            self.speaker.wait_push_to_talk()
            print("BOOT pressed — opening Realtime connection now", flush=True)

    def _set_face(self, state: str) -> None:
        if not isinstance(self.speaker, Esp32Speaker):
            return
        try:
            self.speaker.set_face(state)
            print(f"Face: {state}", flush=True)
        except DeviceError as exc:
            print(f"Face '{state}' skipped: {exc}", flush=True)

    def _finish_realtime(self, result) -> TurnResult:
        if result.skipped:
            self._set_face("idle")
            return TurnResult(
                user_text="",
                reply_text="",
                skipped=True,
                reason=result.reason,
            )
        if not result.reply_audio.is_empty:
            # Keep thinking face visible briefly even if the model replies fast.
            time.sleep(0.7)
            self._set_face("speak")
            try:
                self.speaker.play(result.reply_audio)
            except DeviceError as exc:
                self._set_face("idle")
                return TurnResult(
                    user_text=result.transcript,
                    reply_text=result.transcript,
                    skipped=True,
                    reason=f"Realtime ok but speaker failed: {exc}",
                )
        self._set_face("idle")
        text = result.transcript or "(audio reply)"
        return TurnResult(user_text="", reply_text=text, skipped=False, reason=result.reason)

    def run_audio_turn(self, chunk: AudioChunk) -> TurnResult:
        """Pre-recorded / ``--file`` path: connect → upload chunk → reply → close."""
        if chunk.is_empty:
            return TurnResult(
                user_text="",
                reply_text="",
                skipped=True,
                reason="No speech detected (silence or empty audio).",
            )
        self._set_face("think")
        try:
            result = run_oneshot_turn(chunk)
        except RealtimeError as exc:
            self._set_face("idle")
            return TurnResult(user_text="", reply_text="", skipped=True, reason=str(exc))
        return self._finish_realtime(result)

    def run_voice_turn(self, duration_sec: float = 5.0) -> TurnResult:
        """Live path: connect first, stream mic, one reply, close."""
        self._set_face("listen")
        try:
            result = run_oneshot_listen(
                self.microphone,
                duration_sec=duration_sec,
                on_phase=self._set_face,
            )
        except RealtimeError as exc:
            self._set_face("idle")
            return TurnResult(user_text="", reply_text="", skipped=True, reason=str(exc))
        return self._finish_realtime(result)

    def run_text_turn(self, user_text: str) -> TurnResult:
        """Agent reply only — no Realtime. Price tags still push to ESP LCD when present."""
        reply = self.agent.reply(user_text)
        raw = (reply.text or "").strip()
        spoken, price = split_price_tag(raw)
        if not spoken or spoken in {"!", "?", ".", "…"}:
            spoken = "I did not catch that. Please try again."
            reply = AgentReply(text=spoken)
        else:
            reply = AgentReply(text=spoken)

        if price is not None and isinstance(self.speaker, Esp32Speaker):
            try:
                self.speaker.show_price(price.title, price.value)
            except DeviceError as exc:
                print(f"Price LCD skipped: {exc}", flush=True)

        print(f"Agent: {spoken}", flush=True)
        return TurnResult(user_text=user_text, reply_text=spoken)

    def speak(self, text: str) -> None:
        print(f"(text) {text}", flush=True)


def save_wav_mono(chunk: AudioChunk, path: str) -> None:
    """Write mono float audio as 16-bit PCM WAV."""
    import wave

    import numpy as np

    pcm = (np.clip(chunk.samples, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(chunk.sample_rate)
        wf.writeframes(pcm.tobytes())


def load_wav_mono(path: str, target_rate: int = 16_000) -> AudioChunk:
    """Load a WAV file for demos without a live mic."""
    import wave

    import numpy as np

    from robot.device.base import AudioChunk as AC

    try:
        with wave.open(path, "rb") as wf:
            channels = wf.getnchannels()
            sample_width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except FileNotFoundError as exc:
        raise DeviceError(f"Audio file not found: {path}") from exc
    except wave.Error as exc:
        raise DeviceError(f"Invalid WAV file '{path}': {exc}") from exc

    if sample_width == 2:
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 4:
        data = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sample_width == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise DeviceError(f"Unsupported WAV sample width: {sample_width}")

    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)

    if rate != target_rate and data.size:
        duration = data.size / float(rate)
        dst_len = max(1, int(round(duration * target_rate)))
        x_old = np.linspace(0.0, 1.0, num=data.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
        data = np.interp(x_new, x_old, data).astype(np.float32)
        rate = target_rate

    return AC(samples=data.astype(np.float32), sample_rate=rate)
