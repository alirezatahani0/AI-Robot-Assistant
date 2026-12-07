"""ESP32 device adapters.

Microphone / display remain stubs until firmware catches up.
Speaker streams 16 kHz mono int16 PCM to the bringup TCP `/play` port.
"""

from __future__ import annotations

import os
import socket
import struct
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

import numpy as np

from robot.device.base import AudioChunk, DeviceError, Display, Microphone, Speaker
from robot.device.pins import (
    DEFAULT_ST7789_PINS,
    ST7789_HEIGHT,
    ST7789_WIDTH,
    St7789Esp32Pins,
)

DEFAULT_ESP_HOST = os.environ.get("ROBOT_ESP_HOST", "192.168.0.102")
DEFAULT_PLAY_PORT = int(os.environ.get("ROBOT_ESP_PLAY_PORT", "8080"))


class Esp32Microphone(Microphone):
    def list_devices(self) -> list[str]:
        return []

    def record(self, duration_sec: float, sample_rate: int = 16_000) -> AudioChunk:
        raise DeviceError(
            "Esp32Microphone is not implemented yet. Use LaptopMicrophone "
            "for the MacBook stand-in (ESP mic being replaced)."
        )


class Esp32Speaker(Speaker):
    """Push PCM to bringup firmware over TCP (port 8080 by default).

    Wire format: magic ``PLAY`` + uint32 LE byte length + raw int16 LE mono @ 16 kHz.
    New firmware replies ``RECV\\n`` before the body; older builds stay silent.
    """

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        timeout_sec: float = 60.0,
    ) -> None:
        self.host = (host or DEFAULT_ESP_HOST).strip()
        self.port = int(port if port is not None else DEFAULT_PLAY_PORT)
        self.timeout_sec = timeout_sec

    @classmethod
    def from_url(cls, url: str) -> Esp32Speaker:
        """Accept ``http://192.168.0.102`` or ``192.168.0.102:8080``."""
        raw = (url or "").strip()
        if not raw:
            return cls()
        if "://" not in raw:
            raw = "tcp://" + raw
        parsed = urlparse(raw)
        host = parsed.hostname or DEFAULT_ESP_HOST
        port = parsed.port or DEFAULT_PLAY_PORT
        return cls(host=host, port=port)

    def list_devices(self) -> list[str]:
        return [f"esp32-tcp://{self.host}:{self.port}"]

    def play(self, chunk: AudioChunk) -> None:
        if chunk.is_empty:
            raise DeviceError("Nothing to play (empty audio).")

        samples = np.asarray(chunk.samples, dtype=np.float32)
        rate = chunk.sample_rate
        if rate != 16_000 and len(samples) > 1:
            duration = len(samples) / float(rate)
            new_n = max(1, int(round(duration * 16_000)))
            x_old = np.linspace(0.0, 1.0, num=len(samples), endpoint=False)
            x_new = np.linspace(0.0, 1.0, num=new_n, endpoint=False)
            samples = np.interp(x_new, x_old, samples).astype(np.float32)

        gain = float(os.environ.get("ROBOT_ESP_GAIN", "0.90"))
        x = np.asarray(samples, dtype=np.float32) * gain
        fade = min(256, max(1, len(x) // 20))
        if len(x) > fade * 2:
            ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            x[:fade] *= ramp
            x[-fade:] *= ramp[::-1]
        clipped = np.clip(x, -1.0, 1.0)
        pcm = np.round(clipped * 32767.0).astype("<i2").tobytes()
        # Some bringup builds still cap a single PLAY at ~3s. Chunk longer
        # replies so the ESP never rejects with ERR.
        chunk_bytes = 16_000 * 2 * 2  # 2.0s per TCP play (even byte count)
        hard_cap = 16_000 * 2 * 30
        if len(pcm) > hard_cap:
            pcm = pcm[: hard_cap - (hard_cap % 2)]

        last_exc: OSError | None = None
        offset = 0
        while offset < len(pcm):
            piece = pcm[offset : offset + chunk_bytes]
            if len(piece) & 1:
                piece = piece[:-1]
            if not piece:
                break
            header = b"PLAY" + struct.pack("<I", len(piece))
            pushed = False
            for attempt in range(3):
                try:
                    self._push_pcm(header, piece)
                    pushed = True
                    break
                except OSError as exc:
                    last_exc = exc
                    if attempt < 2:
                        time.sleep(0.5 * (attempt + 1))
                        continue
            if not pushed:
                assert last_exc is not None
                raise DeviceError(
                    f"ESP32 speaker push to {self.host}:{self.port} failed: {last_exc}. "
                    "Check Wi-Fi, OTA bringup firmware with play server, and ROBOT_ESP_HOST."
                ) from last_exc
            offset += len(piece)

    def _push_pcm(self, header: bytes, pcm: bytes) -> None:
        with socket.create_connection((self.host, self.port), timeout=5.0) as sock:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sock.settimeout(self.timeout_sec)
            sock.sendall(header)

            # Firmware always replies RECV before accepting the body. Waiting
            # only 0.5s caused us to blast PCM early → desync → host timeout.
            ack = _recv_line(sock, 10.0)
            if ack.upper() in {"ERR", "MEM"}:
                raise OSError(f"ESP rejected play header: {ack}")
            if ack.lower() != "recv":
                raise OSError(f"ESP play handshake got {ack!r}, expected 'recv'")

            view = memoryview(pcm)
            for off in range(0, len(view), 2048):
                sock.sendall(view[off : off + 2048])

            # OK arrives after streamed playback finishes (realtime).
            done = _recv_line(sock, max(self.timeout_sec, 45.0))
            if done != "OK":
                raise OSError(f"ESP play finished with {done!r}, expected 'OK'")

    def show_price(self, title: str, value: str) -> None:
        """Push a price card to the bringup LCD via GET /price (shows ~10s)."""
        from urllib.parse import quote

        t = (title or "PRICE").strip()[:24]
        v = (value or "--").strip()[:24]
        url = (
            f"http://{self.host}/price?"
            f"t={quote(t, safe='')}&v={quote(v, safe='')}"
        )
        try:
            with urllib.request.urlopen(url, timeout=3.0) as resp:
                if resp.status >= 400:
                    raise DeviceError(f"ESP price display HTTP {resp.status}")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise DeviceError(f"ESP price display failed: {exc}") from exc

    def set_face(self, state: str) -> None:
        """Drive conversation face: listen | think | speak | idle."""
        from urllib.parse import quote

        s = (state or "idle").strip().lower()
        url = f"http://{self.host}/face?state={quote(s, safe='')}"
        try:
            with urllib.request.urlopen(url, timeout=2.5) as resp:
                if resp.status >= 400:
                    raise DeviceError(f"ESP face HTTP {resp.status}")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise DeviceError(f"ESP face '{s}' failed: {exc}") from exc

    def wait_push_to_talk(self, poll_sec: float = 0.2) -> None:
        """Block until ESP BOOT is pressed (GET /ptt returns 1)."""
        url = f"http://{self.host}/ptt"
        while True:
            try:
                with urllib.request.urlopen(url, timeout=2.0) as resp:
                    body = resp.read().decode("ascii", errors="replace").strip()
                if body == "1":
                    return
            except (urllib.error.URLError, TimeoutError, OSError):
                pass
            time.sleep(poll_sec)


def _recv_line(sock: socket.socket, timeout_sec: float) -> str:
    """Read a single LF-terminated line (strip CR)."""
    sock.settimeout(timeout_sec)
    buf = bytearray()
    while True:
        ch = sock.recv(1)
        if not ch:
            break
        if ch == b"\n":
            break
        if ch != b"\r":
            buf.extend(ch)
        if len(buf) > 64:
            break
    return buf.decode("ascii", errors="replace").strip()


class Esp32Display(Display):
    """Stub for the physical ST7789. Documents the default SPI pin map."""

    def __init__(
        self,
        pins: St7789Esp32Pins | None = None,
        width: int = ST7789_WIDTH,
        height: int = ST7789_HEIGHT,
    ) -> None:
        self.pins = pins or DEFAULT_ST7789_PINS
        self._width = width
        self._height = height
        self._backlight = True

    @property
    def width(self) -> int:
        return self._width

    @property
    def height(self) -> int:
        return self._height

    def _nyi(self, op: str) -> None:
        p = self.pins
        raise DeviceError(
            f"Esp32Display.{op} is not implemented in Python yet. "
            f"Wire ST7789 SPI: SCK={p.sck} (SCL), MOSI={p.mosi} (SDA), "
            f"CS={p.cs}, DC={p.dc}, RES={p.res}, BLK={p.blk}; "
            "drive it from firmware with Adafruit ST7789 or TFT_eSPI. "
            "Use LaptopDisplay (`uv run robot eyes`) on the Mac for now."
        )

    def clear(self, color: tuple[int, int, int] = (0, 0, 0)) -> None:
        self._nyi("clear")

    def fill(self, color: tuple[int, int, int]) -> None:
        self._nyi("fill")

    def draw_pixel(self, x: int, y: int, color: tuple[int, int, int]) -> None:
        self._nyi("draw_pixel")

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
        self._nyi("draw_rect")

    def blit_rgb(self, x: int, y: int, image: np.ndarray) -> None:
        self._nyi("blit_rgb")

    def blit_rgb565(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        data: bytes | bytearray | memoryview,
    ) -> None:
        self._nyi("blit_rgb565")

    def set_backlight(self, on: bool) -> None:
        self._backlight = bool(on)
        self._nyi("set_backlight")
