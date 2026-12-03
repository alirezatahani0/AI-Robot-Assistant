#!/usr/bin/env python3
"""Resilient flash for flaky CP2102 USB on macOS (dual Apple/SiLabs ports)."""
from __future__ import annotations

import glob
import os
import subprocess
import sys
import time

PY = sys.executable
ESP = os.path.expanduser("~/.platformio/packages/tool-esptoolpy/esptool.py")
ROOT = os.path.dirname(os.path.abspath(__file__))
BOOT = os.path.join(ROOT, ".pio/build/esp32dev/bootloader.bin")
PART = os.path.join(ROOT, ".pio/build/esp32dev/partitions.bin")
APP = os.path.join(ROOT, ".pio/build/esp32dev/firmware.bin")
CHUNK = 16 * 1024
BAUD = 115200


def candidates() -> list[str]:
    # Prefer SiLabs node when present; fall back to Apple usbserial.
    return sorted(glob.glob("/dev/cu.SLAB*")) + sorted(glob.glob("/dev/cu.usbserial*"))


def openable(port: str) -> bool:
    import serial

    try:
        s = serial.Serial(port, BAUD, timeout=1)
        time.sleep(0.1)
        s.close()
        return True
    except Exception:
        return False


def wait_port(timeout: float = 90.0) -> str:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for p in candidates():
            if openable(p):
                return p
        time.sleep(0.4)
    raise SystemExit("No usable serial port — replug ESP32 USB into the Mac")


def esptool(port: str, args: list[str]) -> int:
    cmd = [
        PY, ESP, "--chip", "esp32", "--port", port, "--baud", str(BAUD),
        "--before", "default_reset", "--after", "no_reset", *args,
    ]
    print(f"$ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd).returncode


def flash_once(port: str, addr_files: list[tuple[str, str]]) -> bool:
    args = ["write_flash", "-z", "--flash_mode", "dio", "--flash_freq", "40m", "--flash_size", "4MB"]
    for addr, path in addr_files:
        args.extend([addr, path])
    return esptool(port, args) == 0


def flash_chunks(addr: int, path: str) -> None:
    with open(path, "rb") as f:
        data = f.read()
    offset = 0
    while offset < len(data):
        n = min(CHUNK, len(data) - offset)
        chunk = f"/tmp/esp_chunk_{addr + offset:06x}.bin"
        with open(chunk, "wb") as out:
            out.write(data[offset : offset + n])
        print(f"chunk 0x{addr + offset:x} +{n} ({offset}/{len(data)})", flush=True)
        ok = False
        for attempt in range(1, 12):
            port = wait_port()
            print(f"  try {attempt} via {port}", flush=True)
            if esptool(
                port,
                [
                    "write_flash",
                    "--flash_mode",
                    "dio",
                    "--flash_freq",
                    "40m",
                    "--flash_size",
                    "4MB",
                    f"0x{addr + offset:x}",
                    chunk,
                ],
            ) == 0:
                ok = True
                break
            time.sleep(1.2)
        os.remove(chunk)
        if not ok:
            raise SystemExit(f"failed at offset {offset}")
        offset += n


def main() -> None:
    for p in (BOOT, PART, APP, ESP):
        if not os.path.exists(p):
            raise SystemExit(f"missing {p}")

    print("Waiting for port…", flush=True)
    port = wait_port()
    print(f"Using {port}", flush=True)

    # Fast path: one write of bootloader+partitions+app
    for attempt in range(1, 6):
        port = wait_port()
        print(f"full write attempt {attempt} on {port}", flush=True)
        if flash_once(
            port,
            [("0x1000", BOOT), ("0x8000", PART), ("0x10000", APP)],
        ):
            # hard reset to boot the new firmware
            port = wait_port()
            subprocess.run(
                [
                    PY, ESP, "--chip", "esp32", "--port", port, "--baud", str(BAUD),
                    "--before", "default_reset", "--after", "hard_reset", "chip_id",
                ],
                check=False,
            )
            print("UPLOAD_OK", flush=True)
            return
        time.sleep(1.5)

    print("Full write failed — falling back to chunked…", flush=True)
    for attempt in range(1, 8):
        port = wait_port()
        if flash_once(port, [("0x1000", BOOT), ("0x8000", PART)]):
            break
        time.sleep(1)
    else:
        raise SystemExit("bootloader/partition flash failed")

    flash_chunks(0x10000, APP)
    port = wait_port()
    subprocess.run(
        [
            PY, ESP, "--chip", "esp32", "--port", port, "--baud", str(BAUD),
            "--before", "default_reset", "--after", "hard_reset", "chip_id",
        ],
        check=False,
    )
    print("UPLOAD_OK", flush=True)


if __name__ == "__main__":
    main()
