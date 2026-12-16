#!/usr/bin/env python3
"""Builds "Eve Executor.app" (and a zip you can send to someone) from the executor folder.

Usage: python3 scripts/build_mac_app.py
Output: dist/Eve Executor.app and dist/Eve-Executor.zip

The app is a thin launcher. It needs a Python with Tk 8.6 on the Mac (the one from python.org works),
keeps its settings in ~/Library/Application Support/Eve Executor, and never contains the secret config or the server key.
"""

from __future__ import annotations

import plistlib
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXECUTOR = ROOT / "executor"
APP_NAME = "Eve Executor"

LAUNCHER = """#!/bin/bash
# Starts the Eve Executor window with a Python that can draw it.
APP="$(cd "$(dirname "$0")/.." && pwd)"
SUPPORT="$HOME/Library/Application Support/Eve Executor"
mkdir -p "$SUPPORT"
export EVE_EXECUTOR_CONFIG="$SUPPORT/config.json"
export EVE_EXECUTOR_STATE="$SUPPORT/state.json"
export PYTHONDONTWRITEBYTECODE=1
for py in /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3 /usr/local/bin/python3 \\
          /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do
  if [ -x "$py" ] && "$py" -c 'import sys, tkinter; sys.exit(0 if float(tkinter.TkVersion) >= 8.6 else 1)' 2>/dev/null; then
    exec "$py" "$APP/Resources/executor/eve_executor.py" "$@"
  fi
done
choice=$(osascript -e 'button returned of (display dialog "Eve Executor needs the free Python from python.org. Install it once, then open Eve Executor again." with title "Eve Executor" buttons {"Cancel", "Open download page"} default button "Open download page" with icon caution)' 2>/dev/null)
if [ "$choice" = "Open download page" ]; then open "https://www.python.org/downloads/macos/"; fi
exit 1
"""

# Files that must never end up inside an app that is shared.
SKIP_NAMES = {"config.json", "state.json", "key.pem", "__pycache__", ".venv", "security-review.md"}


def should_copy(path: Path) -> bool:
    if any(part in SKIP_NAMES for part in path.parts):
        return False
    if path.name.startswith("test_") or path.suffix in {".md", ".pyc"}:
        return False
    return True


def build(out_dir: Path) -> Path:
    app = out_dir / f"{APP_NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    macos = app / "Contents" / "MacOS"
    res = app / "Contents" / "Resources"
    target = res / "executor"
    macos.mkdir(parents=True)
    target.mkdir(parents=True)

    for source in sorted(EXECUTOR.rglob("*")):
        rel = source.relative_to(EXECUTOR)
        if source.is_dir() or not should_copy(rel):
            continue
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)

    icon = EXECUTOR / "assets" / "EveExecutor.icns"
    if icon.exists():
        shutil.copy2(icon, res / "EveExecutor.icns")

    launcher = macos / "eve-executor"
    launcher.write_text(LAUNCHER)
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    info = {
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleIdentifier": "com.eve.executor",
        "CFBundleVersion": "1.0",
        "CFBundleShortVersionString": "1.0",
        "CFBundlePackageType": "APPL",
        "CFBundleExecutable": "eve-executor",
        "CFBundleIconFile": "EveExecutor",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSAppleEventsUsageDescription": "Eve Executor uses Calendar, Reminders, Notes, Messages, Mail and Music to do what you ask Eve.",
        "NSCalendarsUsageDescription": "Eve Executor reads and edits your calendar when you ask Eve.",
        "NSRemindersUsageDescription": "Eve Executor creates and ticks off reminders when you ask Eve.",
        "NSContactsUsageDescription": "Eve Executor looks up a contact when you ask Eve to message or call someone.",
    }
    with open(app / "Contents" / "Info.plist", "wb") as handle:
        plistlib.dump(info, handle)

    # An ad-hoc signature stops macOS from calling the app damaged. It is not a developer signature.
    subprocess.run(["codesign", "--force", "--deep", "-s", "-", str(app)], capture_output=True)
    return app


def zip_app(app: Path) -> Path:
    archive = app.parent / "Eve-Executor.zip"
    if archive.exists():
        archive.unlink()
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(app), str(archive)], check=True)
    return archive


def main() -> int:
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    app = build(out)
    print(f"built {app}")
    try:
        print(f"zipped {zip_app(app)}")
    except (OSError, subprocess.CalledProcessError) as err:
        print(f"zip skipped: {err}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
