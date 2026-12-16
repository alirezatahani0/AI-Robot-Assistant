#!/usr/bin/env python3
"""Start the Eve server and the Mac helper at login, and restart them if they stop.

    python3 scripts/autostart.py install
    python3 scripts/autostart.py uninstall
    python3 scripts/autostart.py status
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = Path.home() / "Library" / "LaunchAgents"
LOGS = Path.home() / "Library" / "Logs" / "Eve"
SERVER_LABEL = "com.eve.server"
EXECUTOR_LABEL = "com.eve.executor"


def render_plist(label: str, args: list[str], cwd: Path, log_dir: Path, path_env: str) -> bytes:
    return plistlib.dumps(
        {
            "Label": label,
            "ProgramArguments": args,
            "WorkingDirectory": str(cwd),
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 10,
            "StandardOutPath": str(log_dir / f"{label}.log"),
            "StandardErrorPath": str(log_dir / f"{label}.err.log"),
            "EnvironmentVariables": {"PATH": path_env},
        }
    )


def agent_specs(root: Path, node: str, python: str, log_dir: Path, path_env: str) -> dict[str, bytes]:
    tsx = root / "server" / "node_modules" / ".bin" / "tsx"
    return {
        SERVER_LABEL: render_plist(SERVER_LABEL, [node, str(tsx), "src/main.ts"], root / "server", log_dir, path_env),
        EXECUTOR_LABEL: render_plist(
            EXECUTOR_LABEL, [python, "eve_executor.py", "--no-gui"], root / "executor", log_dir, path_env
        ),
    }


def _launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def install() -> int:
    node = shutil.which("node")
    python = "/opt/homebrew/bin/python3.14" if Path("/opt/homebrew/bin/python3.14").exists() else sys.executable
    if not node:
        print("node was not found on PATH")
        return 1
    LOGS.mkdir(parents=True, exist_ok=True)
    AGENTS.mkdir(parents=True, exist_ok=True)
    path_env = os.pathsep.join(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"])
    for label, data in agent_specs(ROOT, node, python, LOGS, path_env).items():
        target = AGENTS / f"{label}.plist"
        target.write_bytes(data)
        _launchctl("bootout", f"gui/{os.getuid()}/{label}")
        result = _launchctl("bootstrap", f"gui/{os.getuid()}", str(target))
        print(f"{label}: {'started' if result.returncode == 0 else result.stderr.strip()}")
    print(f"Logs are in {LOGS}")
    return 0


def uninstall() -> int:
    for label in (SERVER_LABEL, EXECUTOR_LABEL):
        _launchctl("bootout", f"gui/{os.getuid()}/{label}")
        target = AGENTS / f"{label}.plist"
        if target.exists():
            target.unlink()
        print(f"{label}: removed")
    return 0


def status() -> int:
    for label in (SERVER_LABEL, EXECUTOR_LABEL):
        result = _launchctl("print", f"gui/{os.getuid()}/{label}")
        print(f"{label}: {'loaded' if result.returncode == 0 else 'not loaded'}")
    return 0


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    handlers = {"install": install, "uninstall": uninstall, "status": status}
    if action not in handlers:
        print(__doc__)
        sys.exit(2)
    sys.exit(handlers[action]())
