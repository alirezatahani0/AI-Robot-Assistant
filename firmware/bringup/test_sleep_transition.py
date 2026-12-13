#!/usr/bin/env python3
"""Sleep transition frames must close cleanly, with the sleep eyes in place."""

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER = HERE / "include" / "face_images.h"
BLOB = HERE / "data" / "faces.bin"
W = 280
WHITE = 0xFFDD
SLEEP = 0xF7FC
EMOTIONS = ("happy", "bored", "excited", "sleep", "sad", "listen", "think", "speak")
EYES = (92, 188)


def fail(msg):
    print("FAIL", msg)
    return 1


def decode(blob, offset):
    packed = blob[offset] | (blob[offset + 1] << 8)
    data = blob[offset + 2 : offset + 2 + packed]
    px = []
    for i in range(0, packed, 4):
        run = data[i] | (data[i + 1] << 8)
        color = data[i + 2] | (data[i + 3] << 8)
        px.extend([color] * run)
    if len(px) != W * 240:
        raise SystemExit("FAIL decoded frame is not a full face")
    return px


def eye_pixels(px, cx):
    white = sleep = 0
    for y in range(70, 151):
        for x in range(cx - 36, cx + 37):
            color = px[y * W + x]
            if color == WHITE:
                white += 1
            elif color == SLEEP:
                sleep += 1
    return white, sleep


def main():
    built = subprocess.run(
        [sys.executable, str(HERE / "gen_face_images.py")],
        cwd=HERE,
        capture_output=True,
        text=True,
    )
    if built.returncode != 0:
        return fail("generator failed: " + built.stderr)

    text = HEADER.read_text()
    offsets = [
        int(v)
        for v in re.search(
            r"FACE_FRAME_OFFSET\[FACE_FRAME_COUNT\] = \{\n  ([^}]+)", text
        ).group(1).split(",")
        if v.strip()
    ]
    transitions = [
        (int(a), int(b), int(c))
        for a, b, c in re.findall(r"\{(\d+), (\d+), (\d+)\}", text)
    ]
    blob = BLOB.read_bytes()

    sleep_still = decode(blob, offsets[EMOTIONS.index("sleep")])
    for cx in EYES:
        white, sleep = eye_pixels(sleep_still, cx)
        if sleep < 80 or white != 0:
            return fail("sleep still does not keep a closed sleep eye in its own eye position")
    center = 0
    for y in range(240):
        for x in range(124, 157):
            if sleep_still[y * W + x] == SLEEP:
                center += 1
    if center:
        return fail("sleep eyes are drawn in the center gap instead of the two eye positions")

    for src, dst in (("bored", "sleep"), ("sleep", "happy"), ("happy", "sleep")):
        start, count, _step = transitions[EMOTIONS.index(src) * 8 + EMOTIONS.index(dst)]
        for frame in range(count):
            px = decode(blob, offsets[start + frame])
            for cx in EYES:
                white, sleep = eye_pixels(px, cx)
                if white and sleep:
                    return fail(
                        f"{src}->{dst} frame {frame} draws the sleep eye over the open eye"
                    )
            center = sum(
                1
                for y in range(240)
                for x in range(124, 157)
                if px[y * W + x] == SLEEP
            )
            if center:
                return fail(f"{src}->{dst} frame {frame} puts sleep-eye pixels in the center")

    print("sleep transition frames ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
