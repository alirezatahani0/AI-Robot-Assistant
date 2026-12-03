"""Cyan visor faces for the ST7789 Mac simulator.

Uses PNG sprites from assets/faces/ (recolored to cyan on navy).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np

from robot.device.base import Display, DeviceError

BG = (0, 28, 48)
FACE = (79, 195, 247)

_FACES_DIR = Path(__file__).resolve().parents[3] / "assets" / "faces"


class FaceId(Enum):
    HAPPY = 0
    SAD = 1
    CONTENT = 2
    UWU = 3
    WINK = 4
    LOOK_R = 5  # earlier oval-eyes test sprite (optional)


FACE_FILES = {
    FaceId.HAPPY: "happy.png",
    FaceId.SAD: "sad.png",
    FaceId.CONTENT: "content.png",
    FaceId.UWU: "uwu.png",
    FaceId.WINK: "wink.png",
    FaceId.LOOK_R: "eyes_right.png",
}

FACE_LABELS = {
    FaceId.HAPPY: "HAPPY",
    FaceId.SAD: "SAD",
    FaceId.CONTENT: "CONTENT",
    FaceId.UWU: "UWU",
    FaceId.WINK: "WINK",
    FaceId.LOOK_R: "LOOK_R",
}


@dataclass(frozen=True)
class EyePose:
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    blink: float = 0.0


def _scale_nearest(img: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    h, w = img.shape[:2]
    if h == new_h and w == new_w:
        return img
    ys = (np.arange(new_h) * h / new_h).astype(np.int32)
    xs = (np.arange(new_w) * w / new_w).astype(np.int32)
    return img[ys][:, xs]


def _recolor_to_cyan(img: np.ndarray) -> np.ndarray:
    """Map ink→cyan, paper→navy. Supports black-on-white or white-on-black."""
    out = np.empty_like(img)
    lum = img.astype(np.int16).sum(axis=2)
    mean = float(lum.mean())
    if mean > 300:
        # White background, dark ink
        ink = lum < 280
    else:
        # Black background, light ink
        ink = lum > 200
    out[:, :] = BG
    out[ink] = FACE
    return out


def load_face_png(path: Path) -> np.ndarray:
    try:
        import pygame
    except ImportError as exc:  # pragma: no cover
        raise DeviceError("pygame is required to load face PNGs.") from exc
    if not path.is_file():
        raise DeviceError(f"Face asset missing: {path}")
    if not pygame.get_init():
        pygame.init()
    surf = pygame.image.load(str(path))
    return np.transpose(pygame.surfarray.array3d(surf), (1, 0, 2)).astype(np.uint8)


class VisorFaces:
    """Draw PNG face sprites scaled to the panel."""

    def __init__(self, display: Display) -> None:
        self.display = display
        self.w = display.width
        self.h = display.height
        self._sprites: dict[FaceId, np.ndarray] = {}
        for face, name in FACE_FILES.items():
            path = _FACES_DIR / name
            if not path.is_file():
                continue
            try:
                self._sprites[face] = self._prepare_sprite(load_face_png(path))
            except DeviceError:
                continue

    def _prepare_sprite(self, img: np.ndarray) -> np.ndarray:
        img = _recolor_to_cyan(img)
        # Fit width, letterbox vertically
        scale = self.w / img.shape[1]
        nh = max(1, int(round(img.shape[0] * scale)))
        # Don't exceed panel height — fit to height if needed
        if nh > self.h:
            scale = self.h / img.shape[0]
            nh = self.h
            nw = max(1, int(round(img.shape[1] * scale)))
        else:
            nw = self.w
        scaled = _scale_nearest(img, nw, nh)
        canvas = np.zeros((self.h, self.w, 3), dtype=np.uint8)
        canvas[:, :] = BG
        y0 = max(0, (self.h - nh) // 2)
        x0 = max(0, (self.w - nw) // 2)
        y1 = min(self.h, y0 + nh)
        x1 = min(self.w, x0 + nw)
        canvas[y0:y1, x0:x1] = scaled[: y1 - y0, : x1 - x0]
        return canvas

    def draw(self, face: FaceId) -> None:
        d = self.display
        d.fill(BG)
        sprite = self._sprites.get(face)
        if sprite is not None:
            d.blit_rgb(0, 0, sprite)
        label = FACE_LABELS[face]
        d.draw_text(max(8, (self.w - len(label) * 8) // 2), self.h - 24, label, FACE)
        d.show()

    def animate_sequence(self, duration_sec: float = 30.0, hold_sec: float = 5.0) -> None:
        # Prefer the five new faces; include LOOK_R only if present
        faces = [f for f in FaceId if f in self._sprites]
        if not faces:
            faces = list(FaceId)
        t0 = time.monotonic()
        idx = 0
        next_switch = t0
        while True:
            now = time.monotonic()
            if now - t0 >= duration_sec:
                break
            if now >= next_switch:
                try:
                    self.draw(faces[idx % len(faces)])
                except DeviceError:
                    break
                idx += 1
                next_switch = now + hold_sec
            time.sleep(1 / 30)


class EyeDemo(VisorFaces):
    def draw(self, face: FaceId | EyePose = FaceId.HAPPY) -> None:  # type: ignore[override]
        if isinstance(face, EyePose):
            super().draw(FaceId.HAPPY)
            return
        super().draw(face)


def run_eye_demo(display: Display, duration_sec: float = 30.0) -> None:
    VisorFaces(display).animate_sequence(duration_sec=duration_sec, hold_sec=5.0)
