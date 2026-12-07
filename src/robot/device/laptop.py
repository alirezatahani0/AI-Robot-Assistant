"""MacBook / Linux host audio via PortAudio (sounddevice) + pygame LCD stand-in."""

from __future__ import annotations

import os
import platform
import sys

import numpy as np
import sounddevice as sd

from robot.device.base import AudioChunk, DeviceError, Display, Microphone, Speaker
from robot.device.pins import ST7789_HEIGHT, ST7789_WIDTH


def _input_device_names() -> list[str]:
    names: list[str] = []
    try:
        for idx, info in enumerate(sd.query_devices()):
            if int(info.get("max_input_channels", 0)) > 0:
                names.append(f"{idx}: {info['name']}")
    except Exception as exc:  # noqa: BLE001 — surface host audio quirks
        raise DeviceError(f"Could not query audio input devices: {exc}") from exc
    return names


def _default_input_device_id() -> int | None:
    """Pick MacBook built-in mic when present; else PortAudio default."""
    try:
        for idx, info in enumerate(sd.query_devices()):
            if int(info.get("max_input_channels", 0)) <= 0:
                continue
            name = str(info.get("name", "")).lower()
            if "macbook" in name and "microphone" in name:
                return idx
        default = sd.default.device
        if isinstance(default, (list, tuple)):
            return int(default[0]) if default[0] is not None else None
        return int(default) if default is not None else None
    except Exception:  # noqa: BLE001
        return None


def _output_device_names() -> list[str]:
    names: list[str] = []
    try:
        for idx, info in enumerate(sd.query_devices()):
            if int(info.get("max_output_channels", 0)) > 0:
                names.append(f"{idx}: {info['name']}")
    except Exception as exc:  # noqa: BLE001
        raise DeviceError(f"Could not query audio output devices: {exc}") from exc
    return names


class LaptopMicrophone(Microphone):
    """Laptop / desktop mic stand-in for the future ESP32 mic."""

    def list_devices(self) -> list[str]:
        return _input_device_names()

    def record(self, duration_sec: float, sample_rate: int = 16_000) -> AudioChunk:
        if duration_sec <= 0:
            raise DeviceError("Record duration must be positive.")

        devices = self.list_devices()
        if not devices:
            raise DeviceError(
                "No microphone found. Plug in a mic, grant OS permission "
                "(System Settings → Privacy → Microphone on macOS), or run "
                "with --text / --file to skip live capture."
            )

        # Prefer the built-in MacBook mic; record at its native rate then resample.
        # Opening at 16 kHz often never engages the real device (no orange mic dot).
        device_id = int(os.environ.get("ROBOT_MIC_DEVICE", "-1"))
        if device_id < 0:
            device_id = _default_input_device_id()
        try:
            info = sd.query_devices(device_id, "input")
            native_rate = int(info.get("default_samplerate") or 44100)
        except Exception:  # noqa: BLE001
            native_rate = 44100
            device_id = None  # type: ignore[assignment]

        frames = max(1, int(duration_sec * native_rate))
        recorded: list[np.ndarray] = []
        try:
            with sd.InputStream(
                device=device_id,
                samplerate=native_rate,
                channels=1,
                dtype="float32",
                blocksize=1024,
            ) as stream:
                print(
                    f"Mic: device={device_id!r} rate={native_rate} for {duration_sec:g}s",
                    flush=True,
                )
                got = 0
                while got < frames:
                    block, overflowed = stream.read(min(1024, frames - got))
                    if overflowed:
                        print("Mic: overflow", flush=True)
                    recorded.append(np.array(block, dtype=np.float32, copy=True))
                    got += block.shape[0]
        except Exception as exc:  # noqa: BLE001
            raise DeviceError(
                f"Microphone recording failed: {exc}. "
                "Check System Settings → Privacy & Security → Microphone "
                "(allow Terminal/Cursor), and ROBOT_MIC_DEVICE."
            ) from exc

        samples = np.concatenate(recorded, axis=0).reshape(-1)
        if samples.size == 0:
            raise DeviceError("Microphone returned empty audio.")

        peak = float(np.max(np.abs(samples)))
        print(f"Mic: peak={peak:.4f}", flush=True)
        if peak < 1e-4:
            return AudioChunk(samples=np.zeros(0, dtype=np.float32), sample_rate=sample_rate)

        if native_rate != sample_rate:
            duration = samples.size / float(native_rate)
            new_n = max(1, int(round(duration * sample_rate)))
            x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
            x_new = np.linspace(0.0, 1.0, num=new_n, endpoint=False)
            samples = np.interp(x_new, x_old, samples).astype(np.float32)

        return AudioChunk(samples=samples, sample_rate=sample_rate)

    def record_streaming(
        self,
        duration_sec: float,
        sample_rate: int = 16_000,
        *,
        block_sec: float = 0.1,
        on_block=None,
    ) -> AudioChunk:
        """Record once, calling ``on_block(AudioChunk)`` for each ~block_sec slice.

        Used by Realtime so the WebSocket can open first, then mic audio is
        appended while the user speaks.
        """
        if duration_sec <= 0:
            raise DeviceError("Record duration must be positive.")

        devices = self.list_devices()
        if not devices:
            raise DeviceError(
                "No microphone found. Plug in a mic, grant OS permission "
                "(System Settings → Privacy → Microphone on macOS)."
            )

        device_id = int(os.environ.get("ROBOT_MIC_DEVICE", "-1"))
        if device_id < 0:
            device_id = _default_input_device_id()
        try:
            info = sd.query_devices(device_id, "input")
            native_rate = int(info.get("default_samplerate") or 44100)
        except Exception:  # noqa: BLE001
            native_rate = 44100
            device_id = None  # type: ignore[assignment]

        total_frames = max(1, int(duration_sec * native_rate))
        block_frames = max(1, int(block_sec * native_rate))
        recorded: list[np.ndarray] = []
        peak = 0.0

        try:
            with sd.InputStream(
                device=device_id,
                samplerate=native_rate,
                channels=1,
                dtype="float32",
                blocksize=min(1024, block_frames),
            ) as stream:
                print(
                    f"Mic stream: device={device_id!r} rate={native_rate} for {duration_sec:g}s",
                    flush=True,
                )
                got = 0
                while got < total_frames:
                    want = min(block_frames, total_frames - got)
                    block, overflowed = stream.read(want)
                    if overflowed:
                        print("Mic: overflow", flush=True)
                    samples = np.asarray(block, dtype=np.float32).reshape(-1)
                    got += samples.size
                    recorded.append(samples)
                    peak = max(peak, float(np.max(np.abs(samples))) if samples.size else 0.0)

                    if on_block is not None and samples.size:
                        out = samples
                        if native_rate != sample_rate:
                            duration = samples.size / float(native_rate)
                            new_n = max(1, int(round(duration * sample_rate)))
                            x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
                            x_new = np.linspace(0.0, 1.0, num=new_n, endpoint=False)
                            out = np.interp(x_new, x_old, samples).astype(np.float32)
                        on_block(AudioChunk(samples=out, sample_rate=sample_rate))
        except Exception as exc:  # noqa: BLE001
            raise DeviceError(
                f"Microphone streaming failed: {exc}. "
                "Check mic permission and ROBOT_MIC_DEVICE."
            ) from exc

        if not recorded:
            raise DeviceError("Microphone returned empty audio.")

        samples = np.concatenate(recorded, axis=0).reshape(-1)
        print(f"Mic stream: peak={peak:.4f}", flush=True)
        if peak < 1e-4:
            return AudioChunk(samples=np.zeros(0, dtype=np.float32), sample_rate=sample_rate)

        if native_rate != sample_rate and samples.size:
            duration = samples.size / float(native_rate)
            new_n = max(1, int(round(duration * sample_rate)))
            x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
            x_new = np.linspace(0.0, 1.0, num=new_n, endpoint=False)
            samples = np.interp(x_new, x_old, samples).astype(np.float32)

        return AudioChunk(samples=samples.astype(np.float32), sample_rate=sample_rate)


class LaptopSpeaker(Speaker):
    """Laptop / desktop speakers stand-in for the future ESP32 amp/speaker."""

    def list_devices(self) -> list[str]:
        return _output_device_names()

    def play(self, chunk: AudioChunk) -> None:
        if chunk.is_empty:
            raise DeviceError("Nothing to play (empty audio).")

        devices = self.list_devices()
        if not devices:
            raise DeviceError(
                "No speaker/output device found. Connect speakers/headphones."
            )

        try:
            sd.play(chunk.samples, samplerate=chunk.sample_rate, blocking=True)
        except Exception as exc:  # noqa: BLE001
            raise DeviceError(f"Speaker playback failed: {exc}") from exc


def describe_host() -> str:
    return f"{platform.system()} {platform.release()} ({platform.machine()}), Python {sys.version.split()[0]}"


def _rgb565_to_rgb(data: bytes | bytearray | memoryview, n: int) -> np.ndarray:
    """Unpack little-endian RGB565 → Nx3 uint8 RGB."""
    raw = np.frombuffer(memoryview(data)[: n * 2], dtype="<u2")
    r = ((raw >> 11) & 0x1F) * 255 // 31
    g = ((raw >> 5) & 0x3F) * 255 // 63
    b = (raw & 0x1F) * 255 // 31
    return np.stack([r, g, b], axis=1).astype(np.uint8)


class LaptopDisplay(Display):
    """pygame window sized like the 1.69\" ST7789 (240×280) panel."""

    def __init__(
        self,
        width: int = ST7789_WIDTH,
        height: int = ST7789_HEIGHT,
        *,
        scale: int = 2,
        title: str = "Robot eyes (ST7789 280x240 landscape)",
        headless: bool = False,
    ) -> None:
        if width <= 0 or height <= 0:
            raise DeviceError("Display size must be positive.")
        if scale <= 0:
            raise DeviceError("Display scale must be positive.")

        self._width = width
        self._height = height
        self._scale = scale
        self._backlight = True
        self._headless = headless
        self._closed = False
        # Logical RGB framebuffer (matches the panel).
        self._fb = np.zeros((height, width, 3), dtype=np.uint8)

        self._pygame = None
        self._screen = None
        self._clock = None
        if not headless:
            try:
                import pygame
            except ImportError as exc:  # pragma: no cover
                raise DeviceError(
                    "pygame is required for the laptop LCD simulator. "
                    "Run `uv sync` then `uv run robot eyes`."
                ) from exc
            self._pygame = pygame
            pygame.init()
            pygame.display.set_caption(title)
            self._screen = pygame.display.set_mode((width * scale, height * scale))
            self._clock = pygame.time.Clock()
            self.show()

    @property
    def width(self) -> int:
        return self._width

    @property
    def height(self) -> int:
        return self._height

    def clear(self, color: tuple[int, int, int] = (0, 0, 0)) -> None:
        self._fb[:, :] = color

    def fill(self, color: tuple[int, int, int]) -> None:
        self.clear(color)

    def draw_pixel(self, x: int, y: int, color: tuple[int, int, int]) -> None:
        if 0 <= x < self._width and 0 <= y < self._height:
            self._fb[y, x] = color

    def draw_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        color: tuple[int, int, int],
        *,
        filled: bool = True,
    ) -> None:
        if w <= 0 or h <= 0:
            return
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self._width, x + w)
        y1 = min(self._height, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        if filled:
            self._fb[y0:y1, x0:x1] = color
            return
        # 1px outline
        self._fb[y0, x0:x1] = color
        self._fb[y1 - 1, x0:x1] = color
        self._fb[y0:y1, x0] = color
        self._fb[y0:y1, x1 - 1] = color

    def blit_rgb(self, x: int, y: int, image: np.ndarray) -> None:
        arr = np.asarray(image)
        if arr.ndim != 3 or arr.shape[2] != 3:
            raise DeviceError("blit_rgb expects an HxWx3 array.")
        h, w, _ = arr.shape
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self._width, x + w)
        y1 = min(self._height, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        sx0 = x0 - x
        sy0 = y0 - y
        self._fb[y0:y1, x0:x1] = arr[sy0 : sy0 + (y1 - y0), sx0 : sx0 + (x1 - x0)]

    def blit_rgb565(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        data: bytes | bytearray | memoryview,
    ) -> None:
        need = width * height
        if len(data) < need * 2:
            raise DeviceError(
                f"RGB565 blit needs {need * 2} bytes, got {len(data)}."
            )
        rgb = _rgb565_to_rgb(data, need).reshape(height, width, 3)
        self.blit_rgb(x, y, rgb)

    def draw_text(
        self,
        x: int,
        y: int,
        text: str,
        color: tuple[int, int, int] = (255, 255, 255),
    ) -> None:
        if self._pygame is None or not text:
            return
        font = self._pygame.font.SysFont("menlo", 14)
        surf = font.render(text, True, color)
        # Stamp into framebuffer via a temporary surface → array path.
        arr = self._pygame.surfarray.array3d(surf).transpose(1, 0, 2)
        self.blit_rgb(x, y, arr)

    def set_backlight(self, on: bool) -> None:
        self._backlight = bool(on)

    def show(self) -> None:
        if self._closed or self._pygame is None or self._screen is None:
            return
        for event in self._pygame.event.get():
            if event.type == self._pygame.QUIT:
                self.close()
                return
        visible = self._fb if self._backlight else np.zeros_like(self._fb)
        # pygame surfarray wants WxHx3
        surf = self._pygame.surfarray.make_surface(
            np.transpose(visible, (1, 0, 2))
        )
        if self._scale != 1:
            surf = self._pygame.transform.scale(
                surf, (self._width * self._scale, self._height * self._scale)
            )
        self._screen.blit(surf, (0, 0))
        self._pygame.display.flip()
        if self._clock is not None:
            self._clock.tick(60)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._pygame is not None:
            self._pygame.display.quit()
            self._pygame.quit()
        self._screen = None
