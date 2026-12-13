#!/usr/bin/env python3
"""Pre-render full-face images and emotion-transition animations into SPIFFS."""

from pathlib import Path

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()

DATA = HERE / "data"
INDEX = HERE / "include" / "face_images.h"

W, H = 280, 240
BG = 0x00E6
FACE = 0x4E5F
WHITE = 0xFFDD
IRIS = 0xCC29
PUPIL = 0x3922
SPARK = 0xFFFF
SPARK_WARM = 0xFF38
BLUSH = 0xF556
SLEEP = 0xF7FC
BROW = 0xF654
SLEEP_BROW = 0xD775
MOUTH_IN = 0x18C3

# happy, bored, excited, sleep, sad, listen, think, speak
EMOTIONS = (
    "happy",
    "bored",
    "excited",
    "sleep",
    "sad",
    "listen",
    "think",
    "speak",
)
TRANSITION_FRAMES = 4
TEST_TRANSITION_FRAMES = 20
TEST_TRANSITION_STEP_MS = 100
WAKE_FRAMES = 16
SPEAK_FRAMES = 4
BLINK_FRAMES = 5
BLINK_STEP_MS = 80
TEST_PAIRS = {
    ("happy", "bored"),
    ("bored", "sleep"),
    ("sleep", "happy"),
    ("happy", "think"),
    ("think", "excited"),
    ("excited", "happy"),
}


def blank():
    return [BG] * (W * H)


def put(px, x, y, color):
    if 0 <= x < W and 0 <= y < H:
        px[y * W + x] = color


def fill_ellipse(px, cx, cy, rx, ry, color):
    for y in range(cy - ry, cy + ry + 1):
        for x in range(cx - rx, cx + rx + 1):
            if rx and ry and ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                put(px, x, y, color)


def fill_circle(px, cx, cy, r, color):
    fill_ellipse(px, cx, cy, r, r, color)


def line(px, x0, y0, x1, y1, color, thick=1):
    steps = int(max(abs(x1 - x0), abs(y1 - y0), 1))
    for i in range(steps + 1):
        x = int(round(x0 + (x1 - x0) * i / steps))
        y = int(round(y0 + (y1 - y0) * i / steps))
        for oy in range(-(thick // 2), thick // 2 + 1):
            for ox in range(-(thick // 2), thick // 2 + 1):
                put(px, x + ox, y + oy, color)


def curve(px, cx, cy, hw, drop, color, thick):
    prev = None
    for x in range(-hw, hw + 1):
        t = x / hw
        y = cy + (1.0 - t * t) * drop
        pt = (cx + x, y)
        if prev:
            line(px, prev[0], prev[1], pt[0], pt[1], color, thick)
        prev = pt


def style(name):
    s = {
        "lid": 0.0,
        "smile": 1.0,
        "mouth": 28,
        "brow_sleep": False,
        "blush": True,
        "look_x": 0,
        "look_y": 0,
        "yawn": 0.0,
        "speak": 0.0,
    }
    if name == "happy":
        s["smile"] = 1.0
        s["mouth"] = 32
    elif name == "bored":
        s["lid"] = 0.42
        s["smile"] = 0.15
        s["mouth"] = 22
        s["look_y"] = 2
    elif name == "excited":
        s["smile"] = 1.0
        s["mouth"] = 38
    elif name == "sleep":
        s["lid"] = 1.0
        s["smile"] = 0.4
        s["mouth"] = 16
        s["brow_sleep"] = True
    elif name == "sad":
        s["smile"] = -1.0
        s["mouth"] = 24
        s["look_y"] = 4
        s["blush"] = False
    elif name == "listen":
        s["smile"] = 0.62
        s["mouth"] = 24
        s["look_y"] = -2
    elif name == "think":
        s["lid"] = 0.45
        s["smile"] = 0.0
        s["mouth"] = 12
        s["look_x"] = 8
        s["blush"] = False
    elif name == "speak":
        s["smile"] = 1.0
        s["mouth"] = 30
        s["speak"] = 0.7
    return s


def lerp_style(a, b, t):
    out = {}
    for key in a:
        if isinstance(a[key], bool):
            out[key] = b[key] if t >= 0.5 else a[key]
        else:
            out[key] = a[key] + (b[key] - a[key]) * t
    return out


def draw_sleep_eye(px, cx, cy):
    curve(px, cx, cy - 2, 26, 12, SLEEP, 3)
    line(px, cx - 18, cy + 6, cx - 22, cy + 14, SLEEP, 1)
    line(px, cx - 8, cy + 10, cx - 9, cy + 18, SLEEP, 1)
    line(px, cx + 8, cy + 10, cx + 9, cy + 18, SLEEP, 1)
    line(px, cx + 18, cy + 6, cx + 22, cy + 14, SLEEP, 1)


def draw_eye(px, cx, cy, lid, look_x, look_y, spark):
    if lid >= 0.94:
        draw_sleep_eye(px, cx, cy)
        return
    fill_ellipse(px, cx, cy, 30, 34, WHITE)
    if lid < 0.62:
        ix = cx + int(look_x)
        iy = cy + 3 + int(look_y)
        fill_circle(px, ix, iy, 15, IRIS)
        fill_circle(px, ix, iy, 7, PUPIL)
        fill_circle(px, ix - 5, iy - 6, 4 if spark else 3, SPARK)
        fill_circle(px, ix + 6, iy + 5, 2, SPARK_WARM)
    line(px, cx - 22, cy - 16, cx - 28, cy - 28, PUPIL, 1)
    line(px, cx - 10, cy - 26, cx - 10, cy - 38, PUPIL, 1)
    line(px, cx + 4, cy - 26, cx + 10, cy - 36, PUPIL, 1)
    line(px, cx + 16, cy - 20, cx + 26, cy - 30, PUPIL, 1)
    if lid > 0.02:
        # Close from the lashes down through the whole eye. The sleep curve
        # is drawn only after this eye is fully closed, at the same place as
        # the sleep still.
        top = cy - 40
        bottom = cy + 36
        cover = int(round(lid * (bottom - top)))
        for y in range(top, top + cover):
            for x in range(cx - 34, cx + 35):
                put(px, x, y, BG)


def draw_brows(px, sleep):
    color = SLEEP_BROW if sleep else BROW
    lift = 3 if sleep else 7
    y = 62 if sleep else 56
    for cx in (92, 188):
        prev = None
        for x in range(-24, 25):
            t = x / 24.0
            yy = y - (1.0 - t * t) * lift
            if prev:
                line(px, prev[0], prev[1], cx + x, yy, color, 2)
            prev = (cx + x, yy)


def render(st, left_lid=None, right_lid=None, spark=False):
    px = blank()
    draw_brows(px, bool(st["brow_sleep"]))
    lid_l = st["lid"] if left_lid is None else left_lid
    lid_r = st["lid"] if right_lid is None else right_lid
    draw_eye(px, 92, 110, lid_l, st["look_x"], st["look_y"], spark)
    draw_eye(px, 188, 110, lid_r, st["look_x"], st["look_y"], spark)
    if st["blush"]:
        fill_ellipse(px, 58, 150, 12, 6, BLUSH)
        fill_ellipse(px, 222, 150, 12, 6, BLUSH)
    if st["yawn"] > 0.05:
        fill_ellipse(px, 140, 178, 8 + int(st["yawn"] * 8), 4 + int(st["yawn"] * 14), MOUTH_IN)
    elif st["speak"] > 0.05:
        fill_ellipse(px, 140, 178, 16 + int(st["speak"] * 8), 6 + int(st["speak"] * 10), MOUTH_IN)
        curve(px, 140, 168, int(st["mouth"]), 3, FACE, 2)
    elif st["smile"] > 0.12:
        curve(px, 140, 172, int(st["mouth"]), 4 + st["smile"] * 8, FACE, 3)
    elif st["smile"] < -0.12:
        curve(px, 140, 184, int(st["mouth"]), -8, FACE, 3)
    else:
        curve(px, 140, 176, int(st["mouth"]), 2, FACE, 2)
    return px


def rle(px):
    out = bytearray()
    i = 0
    n = len(px)
    while i < n:
        color = px[i]
        run = 1
        while i + run < n and px[i + run] == color and run < 65535:
            run += 1
        out += run.to_bytes(2, "little")
        out += int(color).to_bytes(2, "little")
        i += run
    return bytes(out)


def wake_style(i, total):
    t = i / (total - 1)
    st = style("sleep")
    left = 1.0
    right = 1.0
    if t < 0.12:
        return st, left, right
    # left opens, then right, then yawn, then listen smile
    if t < 0.40:
        left = 1.0 - (t - 0.12) / 0.28
    else:
        left = 0.0
    if t < 0.46:
        right = 1.0
    elif t < 0.72:
        right = 1.0 - (t - 0.46) / 0.26
    else:
        right = 0.0
    if t >= 0.72:
        st = lerp_style(style("sleep"), style("listen"), (t - 0.72) / 0.28)
        st["brow_sleep"] = t < 0.82
        if t < 0.90:
            u = (t - 0.72) / 0.18
            st["yawn"] = u if u < 0.55 else max(0.0, 1.0 - (u - 0.55) / 0.45)
        else:
            st["yawn"] = 0.0
            st = style("listen")
    return st, left, right


def main():
    DATA.mkdir(exist_ok=True)
    frames = []
    labels = []

    still_index = {}
    for name in EMOTIONS:
        still_index[name] = len(frames)
        frames.append(rle(render(style(name), spark=name in ("happy", "listen", "excited", "speak"))))
        labels.append(f"still {name}")

    speak_start = len(frames)
    for i in range(SPEAK_FRAMES):
        st = style("speak")
        st["speak"] = 0.25 + 0.75 * ((i % 2))
        frames.append(rle(render(st, spark=i % 2 == 0)))
        labels.append(f"speak loop {i}")

    blink_start = len(frames)
    for i, lid in enumerate((0.28, 0.62, 1.0, 0.62, 0.28)):
        st = style("happy")
        st["lid"] = lid
        frames.append(rle(render(st, spark=lid < 0.5)))
        labels.append(f"happy blink {i}")

    transitions = []
    for src in EMOTIONS:
        for dst in EMOTIONS:
            if src == dst:
                transitions.append((still_index[dst], 1, 0))
                continue
            start = len(frames)
            if src == "sleep" and dst == "listen":
                count = WAKE_FRAMES
                step = 180
                for i in range(count):
                    st, left, right = wake_style(i, count)
                    frames.append(rle(render(st, left, right, spark=left < 0.4)))
                    labels.append(f"wake {i}")
            elif (src, dst) in TEST_PAIRS:
                count = TEST_TRANSITION_FRAMES
                step = TEST_TRANSITION_STEP_MS
                a = style(src)
                b = style(dst)
                for i in range(count):
                    t = i / (count - 1)
                    frames.append(rle(render(lerp_style(a, b, t), spark=t > 0.6)))
                    labels.append(f"{src}->{dst} {i}")
            else:
                count = TRANSITION_FRAMES
                step = 90
                a = style(src)
                b = style(dst)
                for i in range(count):
                    t = i / (count - 1)
                    frames.append(rle(render(lerp_style(a, b, t), spark=t > 0.6)))
                    labels.append(f"{src}->{dst} {i}")
            transitions.append((start, count, step))

    blob = bytearray()
    offsets = []
    for frame in frames:
        offsets.append(len(blob))
        blob += len(frame).to_bytes(2, "little")
        blob += frame
    (DATA / "faces.bin").write_bytes(blob)

    lines = [
        "// Auto-generated face image index. Frames live in SPIFFS /faces.bin.",
        "#pragma once",
        "#include <Arduino.h>",
        f"static constexpr int FACE_IMAGE_W = {W};",
        f"static constexpr int FACE_IMAGE_H = {H};",
        f"static constexpr int FACE_IMAGE_PIXELS = {W * H};",
        f"static constexpr int FACE_STILL_COUNT = {len(EMOTIONS)};",
        f"static constexpr int FACE_SPEAK_START = {speak_start};",
        f"static constexpr int FACE_SPEAK_COUNT = {SPEAK_FRAMES};",
        f"static constexpr int FACE_BLINK_START = {blink_start};",
        f"static constexpr int FACE_BLINK_COUNT = {BLINK_FRAMES};",
        f"static constexpr int FACE_BLINK_STEP_MS = {BLINK_STEP_MS};",
        f"static constexpr int FACE_TRANSITION_COUNT = {len(EMOTIONS) * len(EMOTIONS)};",
        "struct FaceTransition { uint16_t start; uint8_t count; uint16_t step_ms; };",
        "static const uint16_t FACE_STILL_FRAME[FACE_STILL_COUNT] = {",
        "  " + ", ".join(str(still_index[name]) for name in EMOTIONS),
        "};",
        "static const FaceTransition FACE_TRANSITIONS[FACE_TRANSITION_COUNT] = {",
    ]
    for start, count, step in transitions:
        lines.append(f"  {{{start}, {count}, {step}}},")
    lines.append("};")
    lines.append(f"static constexpr int FACE_FRAME_COUNT = {len(frames)};")
    lines.append("static const uint32_t FACE_FRAME_OFFSET[FACE_FRAME_COUNT] = {")
    lines.append("  " + ", ".join(str(v) for v in offsets))
    lines.append("};")
    INDEX.write_text("\n".join(lines) + "\n")
    sizes = [len(f) for f in frames]
    print(
        f"frames={len(frames)} blob={len(blob)} "
        f"min={min(sizes)} max={max(sizes)} avg={sum(sizes)//len(sizes)}"
    )
    print("labels", len(labels))


main()
