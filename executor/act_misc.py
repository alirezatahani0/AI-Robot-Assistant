"""Apps, the clipboard, folders, and disk space."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from registry import SHORT_NAME, Action, CommandError, clip, fail, ok, osascript, plain_text, register

FOLDERS = {
    "desktop": "Desktop",
    "documents": "Documents",
    "downloads": "Downloads",
    "pictures": "Pictures",
    "music": "Music",
    "movies": "Movies",
    "home": "",
}
MAX_CLIPBOARD = 300

QUIT_SCRIPT = "on run argv\ntell application (item 1 of argv) to quit\nend run"
HIDE_SCRIPT = (
    "on run argv\n"
    'tell application "System Events" to set visible of process (item 1 of argv) to false\n'
    "end run"
)


def _home() -> Path:
    return Path.home()


def _app_name(body: str) -> str:
    return plain_text(body, "app name", SHORT_NAME)


def _quit_app(arg: str, run) -> dict:
    result = osascript(run, QUIT_SCRIPT, arg)
    return ok(f"quit {arg}") if result.returncode == 0 else fail(f"could not quit {arg}")


def _hide_app(arg: str, run) -> dict:
    result = osascript(run, HIDE_SCRIPT, arg)
    return ok(f"hid {arg}") if result.returncode == 0 else fail(f"could not hide {arg}")


def _get_clipboard(_arg: str, run) -> dict:
    result = run(["pbpaste"], capture_output=True, text=True, timeout=5)
    if result.returncode != 0:
        return fail("could not read the clipboard")
    text = " ".join((result.stdout or "").split())
    if not text:
        return ok("the clipboard is empty")
    return ok("clipboard: " + clip(text, MAX_CLIPBOARD))


def _parse_clipboard_text(body: str) -> str:
    return plain_text(body, "clipboard text")


def _set_clipboard(arg: str, run) -> dict:
    result = run(["pbcopy"], input=arg, capture_output=True, text=True, timeout=5)
    return ok("copied to the clipboard") if result.returncode == 0 else fail("could not write the clipboard")


def _parse_folder(body: str) -> str:
    name = body.strip()
    if name not in FOLDERS:
        raise CommandError("folder must be one of " + ", ".join(sorted(FOLDERS)))
    return name


def _run_open_folder(arg: str, run) -> dict:
    path = _home() / FOLDERS[arg]
    result = run(["open", str(path)], capture_output=True, text=True, timeout=10)
    return ok(f"opened {arg}") if result.returncode == 0 else fail(f"could not open {arg}")


def recent_files(folder: Path, limit: int = 5) -> list[str]:
    entries = []
    try:
        for item in folder.iterdir():
            if item.name.startswith(".") or not item.is_file():
                continue
            entries.append((item.stat().st_mtime, item.name))
    except OSError:
        return []
    entries.sort(reverse=True)
    return [name for _mtime, name in entries[:limit]]


def _run_recent(arg: str, _run) -> dict:
    names = recent_files(_home() / FOLDERS[arg])
    if not names:
        return ok(f"no recent files in {arg}")
    return ok(f"recent in {arg}: " + "; ".join(names))


def _run_disk(_arg: str, _run) -> dict:
    usage = shutil.disk_usage("/")
    free_gb = usage.free / 1e9
    total_gb = usage.total / 1e9
    return ok(f"{free_gb:.0f} GB free of {total_gb:.0f} GB")


def _no_args(body: str) -> str:
    return body


register(Action("QUIT_APP", True, _app_name, _quit_app))
register(Action("HIDE_APP", True, _app_name, _hide_app))
register(Action("GET_CLIPBOARD", False, _no_args, _get_clipboard))
register(Action("SET_CLIPBOARD", True, _parse_clipboard_text, _set_clipboard))
register(Action("OPEN_FOLDER", True, _parse_folder, _run_open_folder))
register(Action("LIST_RECENT_FILES", True, _parse_folder, _run_recent))
register(Action("GET_DISK", False, _no_args, _run_disk))
