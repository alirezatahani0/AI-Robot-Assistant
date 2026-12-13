#!/usr/bin/env python3
"""Build-time RGB565 face grids, same storage shape as blink_eye_frames.h."""

from pathlib import Path

try:
    _HERE = Path(__file__).resolve().parent
except NameError:
    _HERE = Path.cwd()
OUT = _HERE / "include" / "face_frames.h"

COL_BG = 0x00E6
COL_FACE = 0x4E5F
COL_WHITE = 0xFFDD
COL_IRIS = 0xCC29
COL_PUPIL = 0x3922
COL_SPARK = 0xFFFF
COL_SPARK_WARM = 0xFF38
COL_BLUSH = 0xF556
COL_SLEEP = 0xF7FC
COL_BROW = 0xF654
COL_SLEEP_BROW = 0xD775
COL_MOUTH_IN = 0x18C3

EYE_W = 68
EYE_H = 84
EYE_CX = 34
EYE_CY = 46
EYE_LIDS = 8
MOUTH_W = 100
MOUTH_H = 50
BROW_W = 188
BROW_H = 32
BLUSH_W = 208
BLUSH_H = 20


def rgb(c):
    return (((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31)


def pack(rgb_t):
    r, g, b = rgb_t
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def blend(dst, src, a):
    if a <= 0:
        return dst
    if a >= 1:
        return src
    dr, dg, db = rgb(dst)
    sr, sg, sb = rgb(src)
    return pack((
        int(dr + (sr - dr) * a),
        int(dg + (sg - dg) * a),
        int(db + (sb - db) * a),
    ))


class Canvas:
    def __init__(self, w, h, fill=COL_BG):
        self.w = w
        self.h = h
        self.px = [fill] * (w * h)

    def put(self, x, y, color, a=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = y * self.w + x
            self.px[i] = blend(self.px[i], color, a)

    def fill_ellipse(self, cx, cy, rx, ry, color):
        for y in range(int(cy - ry - 1), int(cy + ry + 2)):
            for x in range(int(cx - rx - 1), int(cx + rx + 2)):
                nx = (x + 0.5 - cx) / rx
                ny = (y + 0.5 - cy) / ry
                d = nx * nx + ny * ny
                if d <= 0.82:
                    self.put(x, y, color, 1.0)
                elif d < 1.08:
                    self.put(x, y, color, max(0.0, (1.08 - d) / 0.26))

    def fill_circle(self, cx, cy, r, color):
        self.fill_ellipse(cx, cy, r, r, color)

    def line(self, x0, y0, x1, y1, color, thick=1):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            x = x0 + (x1 - x0) * i / steps
            y = y0 + (y1 - y0) * i / steps
            for oy in range(-(thick // 2), thick // 2 + 1):
                for ox in range(-(thick // 2), thick // 2 + 1):
                    self.put(int(round(x)) + ox, int(round(y)) + oy, color)

    def curve(self, cx, cy, hw, drop, color, thick):
        prev = None
        for x in range(-hw, hw + 1):
            t = x / hw
            y = cy + (1.0 - t * t) * drop
            pt = (cx + x, y)
            if prev:
                self.line(prev[0], prev[1], pt[0], pt[1], color, thick)
            prev = pt


def sleep_eye(c):
    c.curve(EYE_CX, EYE_CY - 2, 24, 12, COL_SLEEP, 3)
    c.line(EYE_CX - 18, EYE_CY + 6, EYE_CX - 22, EYE_CY + 14, COL_SLEEP, 1)
    c.line(EYE_CX - 8, EYE_CY + 10, EYE_CX - 9, EYE_CY + 18, COL_SLEEP, 1)
    c.line(EYE_CX + 8, EYE_CY + 10, EYE_CX + 9, EYE_CY + 18, COL_SLEEP, 1)
    c.line(EYE_CX + 18, EYE_CY + 6, EYE_CX + 22, EYE_CY + 14, COL_SLEEP, 1)


def render_eye(lid, spark, look_x=0, look_y=0):
    c = Canvas(EYE_W, EYE_H)
    close = lid / (EYE_LIDS - 1)
    if close >= 0.94:
        sleep_eye(c)
        return c.px
    c.fill_ellipse(EYE_CX, EYE_CY, 24, 28, COL_WHITE)
    if close < 0.62:
        px = EYE_CX + look_x
        py = EYE_CY + 3 + look_y
        c.fill_circle(px, py, 13, COL_IRIS)
        c.fill_circle(px, py, 6, COL_PUPIL)
        spark_r = 4 if spark else 3
        c.fill_circle(px - 5, py - 6, spark_r, COL_SPARK)
        c.fill_circle(px + 6, py + 5, 2, COL_SPARK_WARM)
    c.line(EYE_CX - 22, EYE_CY - 16, EYE_CX - 28, EYE_CY - 28, COL_PUPIL, 1)
    c.line(EYE_CX - 10, EYE_CY - 26, EYE_CX - 10, EYE_CY - 38, COL_PUPIL, 1)
    c.line(EYE_CX + 4, EYE_CY - 26, EYE_CX + 10, EYE_CY - 36, COL_PUPIL, 1)
    c.line(EYE_CX + 16, EYE_CY - 20, EYE_CX + 26, EYE_CY - 30, COL_PUPIL, 1)
    if close > 0.02:
        cover = int(round(close * (28 * 2 + 6)))
        top = EYE_CY - 28 - 6
        for y in range(top, top + cover):
            for x in range(EYE_CX - 29, EYE_CX + 30):
                c.put(x, y, COL_BG)
        if close > 0.45:
            sleep_eye(c)
    return c.px


def render_mouth(kind):
    c = Canvas(MOUTH_W, MOUTH_H)
    cx, cy = 50, 20
    if kind == "sleep":
        c.curve(cx, cy, 16, 5, COL_FACE, 3)
    elif kind == "listen":
        c.curve(cx, cy, 24, 8, COL_FACE, 3)
    elif kind == "idle":
        c.curve(cx, cy, 28, 10, COL_FACE, 3)
    elif kind == "happy":
        c.curve(cx, cy, 34, 12, COL_FACE, 3)
    elif kind == "speak0":
        c.fill_ellipse(cx, cy + 6, 16, 7, COL_MOUTH_IN)
        c.curve(cx, cy, 22, 4, COL_FACE, 2)
    elif kind == "speak1":
        c.fill_ellipse(cx, cy + 8, 20, 12, COL_MOUTH_IN)
        c.curve(cx, cy - 2, 26, 3, COL_FACE, 2)
    elif kind == "yawn0":
        c.fill_ellipse(cx, cy + 6, 9, 6, COL_MOUTH_IN)
    elif kind == "yawn1":
        c.fill_ellipse(cx, cy + 8, 12, 11, COL_MOUTH_IN)
    elif kind == "yawn2":
        c.fill_ellipse(cx, cy + 8, 16, 16, COL_MOUTH_IN)
    elif kind == "think":
        c.curve(cx, cy + 2, 12, 2, COL_FACE, 2)
    elif kind == "sad":
        c.curve(cx, cy + 10, 22, -8, COL_FACE, 3)
    return c.px


def render_brows(sleep):
    c = Canvas(BROW_W, BROW_H)
    color = COL_SLEEP_BROW if sleep else COL_BROW
    lift = 3 if sleep else 7
    y = 18 if sleep else 16
    for cx in (42, 146):
        prev = None
        for x in range(-24, 25):
            t = x / 24
            yy = y - (1.0 - t * t) * lift
            if prev:
                c.line(prev[0], prev[1], cx + x, yy, color, 2)
            prev = (cx + x, yy)
    return c.px


def render_blush(on):
    c = Canvas(BLUSH_W, BLUSH_H)
    if on:
        c.fill_ellipse(26, 10, 11, 5, COL_BLUSH)
        c.fill_ellipse(BLUSH_W - 26, 10, 11, 5, COL_BLUSH)
    return c.px


def emit_array(name, frames, pixels):
    lines = [f"static const uint16_t {name}[{len(frames)}][{pixels}] PROGMEM = {{"]
    for fi, frame in enumerate(frames):
        lines.append(f"  {{ // frame {fi}")
        row = []
        for i, px in enumerate(frame):
            row.append(f"0x{px:04X}")
            if len(row) == 8:
                lines.append("    " + ", ".join(row) + ",")
                row = []
        if row:
            lines.append("    " + ", ".join(row) + ",")
        lines.append("  },")
    lines.append("};")
    return "\n".join(lines)


def lid_frame(open01):
    close = 1.0 - open01
    return int(round(close * (EYE_LIDS - 1)))


def wake_open(t, start, dur):
    if t <= start:
        return 0.0
    if t >= start + dur:
        return 1.0
    u = (t - start) / dur
    return u * u * (3.0 - 2.0 * u)


def main():
    eyes = []
    for spark in (0, 1):
        for lid in range(EYE_LIDS):
            eyes.append(render_eye(lid, spark))

    mouths = [render_mouth(k) for k in (
        "idle", "listen", "speak0", "speak1", "sleep",
        "yawn0", "yawn1", "yawn2", "think", "sad", "happy",
    )]
    brows = [render_brows(False), render_brows(True)]
    blush = [render_blush(True), render_blush(False)]

    def cell(left, right, mouth, brow, blush_i, hold):
        return f"  {{{left}, {right}, {mouth}, {brow}, {blush_i}, {hold}}},"

    idle = [
        cell(0, 0, 0, 0, 0, 900),
        cell(8, 8, 0, 0, 0, 800),
    ]
    listen = [
        cell(0, 0, 1, 0, 0, 500),
        cell(8, 8, 1, 0, 0, 500),
    ]
    speak = [
        cell(0, 0, 2, 0, 0, 180),
        cell(8, 8, 3, 0, 0, 180),
        cell(0, 0, 10, 0, 0, 180),
        cell(8, 8, 3, 0, 0, 180),
    ]
    sleep = [
        cell(7, 7, 4, 1, 0, 1200),
        cell(7, 7, 4, 1, 0, 1200),
    ]
    think = [cell(3, 3, 8, 0, 1, 700)]
    happy = [cell(0, 0, 10, 0, 0, 800), cell(8, 8, 10, 0, 0, 800)]
    bored = [cell(3, 3, 0, 0, 1, 900)]
    excited = [cell(8, 8, 10, 0, 0, 400), cell(0, 0, 3, 0, 0, 400)]
    sad = [cell(2, 2, 9, 0, 1, 900)]

    wake = []
    for t in range(0, 3100, 100):
        left = lid_frame(wake_open(t, 320, 700))
        right = lid_frame(wake_open(t, 1180, 700))
        brow = 1 if t < 1900 else 0
        if t < 1960:
            mouth = 4
        elif t < 2040:
            mouth = 5
        elif t < 2350:
            mouth = 6
        elif t < 2680:
            mouth = 7
        elif t < 2920:
            mouth = 6
        else:
            mouth = 1
        spark = 8 if (t >= 1020 and (t // 200) % 2 == 0) else 0
        wake.append(cell(left + spark, right + spark, mouth, brow, 0, 100))

    parts = [
        "// Auto-generated RGB565 face grids. Do not hand-edit.",
        "// Same storage as blink_eye_frames.h: PROGMEM frame tables, blitted by face_blit.h.",
        "#pragma once",
        "#include <Arduino.h>",
        "",
        f"static constexpr int FACE_EYE_W = {EYE_W};",
        f"static constexpr int FACE_EYE_H = {EYE_H};",
        f"static constexpr int FACE_EYE_LIDS = {EYE_LIDS};",
        f"static constexpr int FACE_EYE_FRAMES = {len(eyes)};",
        f"static constexpr int FACE_EYE_PIXELS = FACE_EYE_W * FACE_EYE_H;",
        f"static constexpr int FACE_MOUTH_W = {MOUTH_W};",
        f"static constexpr int FACE_MOUTH_H = {MOUTH_H};",
        f"static constexpr int FACE_MOUTH_FRAMES = {len(mouths)};",
        f"static constexpr int FACE_MOUTH_PIXELS = FACE_MOUTH_W * FACE_MOUTH_H;",
        f"static constexpr int FACE_BROW_W = {BROW_W};",
        f"static constexpr int FACE_BROW_H = {BROW_H};",
        f"static constexpr int FACE_BROW_FRAMES = {len(brows)};",
        f"static constexpr int FACE_BROW_PIXELS = FACE_BROW_W * FACE_BROW_H;",
        f"static constexpr int FACE_BLUSH_W = {BLUSH_W};",
        f"static constexpr int FACE_BLUSH_H = {BLUSH_H};",
        f"static constexpr int FACE_BLUSH_FRAMES = {len(blush)};",
        f"static constexpr int FACE_BLUSH_PIXELS = FACE_BLUSH_W * FACE_BLUSH_H;",
        "static constexpr int FACE_WAKE_STEP_MS = 100;",
        "",
        "// Eye grid: 0-7 lid open->closed sparkle A, 8-15 same lids with sparkle B.",
        "// Closed frames are the innocent sleep eye.",
        emit_array("FACE_EYE_ATLAS", eyes, EYE_W * EYE_H),
        "",
        "// Mouth grid: idle, listen, speak narrow, speak wide, sleep, yawn 0-2, think, sad, happy.",
        emit_array("FACE_MOUTH_ATLAS", mouths, MOUTH_W * MOUTH_H),
        "",
        emit_array("FACE_BROW_ATLAS", brows, BROW_W * BROW_H),
        "",
        emit_array("FACE_BLUSH_ATLAS", blush, BLUSH_W * BLUSH_H),
        "",
        "struct FaceCell {",
        "  uint8_t left;",
        "  uint8_t right;",
        "  uint8_t mouth;",
        "  uint8_t brow;",
        "  uint8_t blush;",
        "  uint16_t hold_ms;",
        "};",
        "",
    ]

    def emit_grid(name, rows):
        parts.append(f"static const FaceCell {name}[{len(rows)}] PROGMEM = {{")
        parts.extend(rows)
        parts.append("};")
        parts.append(f"static constexpr int {name}_COUNT = {len(rows)};")
        parts.append("")

    emit_grid("FACE_IDLE_GRID", idle)
    emit_grid("FACE_LISTEN_GRID", listen)
    emit_grid("FACE_SPEAK_GRID", speak)
    emit_grid("FACE_SLEEP_GRID", sleep)
    emit_grid("FACE_WAKE_GRID", wake)
    emit_grid("FACE_THINK_GRID", think)
    emit_grid("FACE_HAPPY_GRID", happy)
    emit_grid("FACE_BORED_GRID", bored)
    emit_grid("FACE_EXCITED_GRID", excited)
    emit_grid("FACE_SAD_GRID", sad)

    OUT.write_text("\n".join(parts) + "\n")
    print(f"wrote {OUT} eyes={len(eyes)} mouths={len(mouths)} wake={len(wake)}")


main()
