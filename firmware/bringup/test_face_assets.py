#!/usr/bin/env python3
"""Check that the boot face test is stored as playable image frames."""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER = HERE / "include" / "face_images.h"
BLOB = HERE / "data" / "faces.bin"
SPIFFS_BUDGET = 1_041_408

TEST_PAIRS = (
    ("happy", "bored"),
    ("bored", "sleep"),
    ("sleep", "happy"),
    ("happy", "think"),
    ("think", "excited"),
    ("excited", "happy"),
)
EMOTIONS = ("happy", "bored", "excited", "sleep", "sad", "listen", "think", "speak")


def fail(msg):
    print("FAIL", msg)
    return 1


def parse_header(text):
    values = {}
    transitions = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("static constexpr int FACE_") and "=" in line:
            name, raw = line.split("=", 1)
            name = name.split()[-1]
            values[name] = int(raw.strip().rstrip(";"))
        if line.startswith("{") and line.endswith("},"):
            parts = [int(p.strip()) for p in line.strip("{},").split(",")]
            if len(parts) == 3:
                transitions.append(tuple(parts))
    return values, transitions


def main():
    built = subprocess.run(
        [sys.executable, str(HERE / "gen_face_images.py")],
        cwd=HERE,
        capture_output=True,
        text=True,
    )
    if built.returncode != 0:
        return fail("generator failed: " + built.stderr)

    if not HEADER.exists() or not BLOB.exists():
        return fail("generator did not write the face pack")

    values, transitions = parse_header(HEADER.read_text())
    if len(transitions) != 64:
        return fail("expected one stored transition slot per emotion pair")

    blink_count = values.get("FACE_BLINK_COUNT", 0)
    blink_step = values.get("FACE_BLINK_STEP_MS", 0)
    if blink_count != 5 or blink_step != 80:
        return fail("smile blink is not stored as the 5-frame animation the boot test plays")
    blink_ms = blink_count * blink_step

    for src, dst in TEST_PAIRS:
        index = EMOTIONS.index(src) * 8 + EMOTIONS.index(dst)
        start, count, step = transitions[index]
        duration = count * step
        if count != 20 or step != 100:
            return fail(f"{src}->{dst} is not stored as a 2s frame animation")
        if duration < 1800 or duration > 2200:
            return fail(f"{src}->{dst} lasts {duration}ms, expected about 2s")
        if start < 0:
            return fail(f"{src}->{dst} has no stored start frame")

    size = BLOB.stat().st_size
    if size <= 0 or size > SPIFFS_BUDGET:
        return fail(f"face pack is {size} bytes and does not fit the flash budget")

    print(f"face assets ok blink={blink_ms}ms pack={size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
