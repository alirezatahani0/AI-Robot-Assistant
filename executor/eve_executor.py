#!/usr/bin/env python3
"""Mac executor for Eve tool commands."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SERVER = "wss://127.0.0.1:8788/executor"
SYSTEM_PYTHON = "/usr/bin/python3"
BREW_PYTHON = "/opt/homebrew/bin/python3.14"


def config_path() -> Path:
    """The packaged Mac app keeps its settings in Application Support and says so with EVE_EXECUTOR_CONFIG."""
    override = os.environ.get("EVE_EXECUTOR_CONFIG", "").strip()
    return Path(override) if override else HERE / "config.json"


def load_config() -> tuple[str, str]:
    path = config_path()
    data = json.loads(path.read_text()) if path.exists() else {}
    server = str(data.get("server") or "").strip() or DEFAULT_SERVER
    token = str(data.get("token") or "").strip()
    if not token:
        raise RuntimeError("executor token is required")
    if not server.startswith("wss://"):
        raise RuntimeError("executor server must use wss://")
    return server, token


def save_config(server: str, token: str) -> None:
    server = server.strip()
    token = token.strip()
    if not token:
        raise RuntimeError("executor token is required")
    if not server.startswith("wss://"):
        raise RuntimeError("executor server must use wss://")
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"server": server, "token": token}, indent=2) + "\n")


def _tk_paints() -> bool:
    try:
        import tkinter

        return float(tkinter.TkVersion) >= 8.6
    except Exception:
        return False


def _reexec_for_tk() -> None:
    candidates = [
        BREW_PYTHON,
        "/opt/homebrew/bin/python3",
        str(HERE / ".venv" / "bin" / "python"),
        SYSTEM_PYTHON,
    ]
    for candidate in candidates:
        if not Path(candidate).exists():
            continue
        if Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        os.execv(candidate, [candidate, str(Path(__file__).resolve()), *sys.argv[1:]])


def main() -> None:
    if "--no-gui" in sys.argv:
        from runtime import run_headless

        run_headless()
        return
    if not _tk_paints():
        _reexec_for_tk()
    try:
        import tkinter  # noqa: F401
    except ImportError:
        try:
            from objc_gui import run_gui
        except ImportError as err:
            raise SystemExit("Tk is unavailable and the PyObjC window is not installed") from err
    else:
        from gui import run_gui
    run_gui()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
