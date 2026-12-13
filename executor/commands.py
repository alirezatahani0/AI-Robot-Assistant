"""Exact Mac executor commands. No free-form parsing."""

from __future__ import annotations

import re
import subprocess
from datetime import datetime, timezone

APP_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'+-]{0,63}$")
REMINDER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'!?-]{0,199}$")
MAX_COMMAND = 240


class CommandError(ValueError):
    pass


def _reject_unsafe(value: str, label: str) -> None:
    if any(mark in value for mark in ("..", "/", "\\", "://", "\n", "\r")):
        raise CommandError(f"{label} has unexpected content")


def parse_command(line: str) -> tuple[str, str | None]:
    if not isinstance(line, str) or len(line) > MAX_COMMAND or "\n" in line or "\r" in line:
        raise CommandError("command is not allowed")
    text = line.strip()
    if text == "OPEN_CALENDAR":
        return "OPEN_CALENDAR", None
    if text == "OPEN_NOTES":
        return "OPEN_NOTES", None
    if text.startswith("OPEN_APP "):
        name = text[len("OPEN_APP ") :].strip()
        if not name:
            raise CommandError("OPEN_APP needs an app name")
        _reject_unsafe(name, "app name")
        if not APP_NAME.fullmatch(name):
            raise CommandError("app name is not allowed")
        return "OPEN_APP", name
    if text.startswith("SET_REMINDER "):
        reminder = text[len("SET_REMINDER ") :].strip()
        if not reminder:
            raise CommandError("SET_REMINDER needs text")
        _reject_unsafe(reminder, "reminder text")
        if not REMINDER.fullmatch(reminder):
            raise CommandError("reminder text is not allowed")
        return "SET_REMINDER", reminder
    raise CommandError("unknown command")


def log_command(accepted: bool, command: str, status: str) -> None:
    stamp = datetime.now(timezone.utc).isoformat()
    kind = "accepted" if accepted else "rejected"
    print(f"{stamp} {kind} {command} {status}", flush=True)


def execute_command(line: str, run=subprocess.run) -> dict:
    try:
        verb, arg = parse_command(line)
    except CommandError as err:
        result = {"ok": False, "status": str(err)}
        log_command(False, str(line), result["status"])
        return result

    if verb == "OPEN_CALENDAR":
        script = 'tell application "Calendar" to activate'
        result = run(["osascript", "-e", script], capture_output=True, text=True)
        outcome = (
            {"ok": True, "status": "opened Calendar"}
            if result.returncode == 0
            else {"ok": False, "status": "Calendar did not open"}
        )
    elif verb == "OPEN_NOTES":
        script = 'tell application "Notes" to activate'
        result = run(["osascript", "-e", script], capture_output=True, text=True)
        outcome = (
            {"ok": True, "status": "opened Notes"}
            if result.returncode == 0
            else {"ok": False, "status": "Notes did not open"}
        )
    elif verb == "OPEN_APP":
        result = run(["open", "-a", arg], capture_output=True, text=True)
        outcome = (
            {"ok": True, "status": f"opened {arg}"}
            if result.returncode == 0
            else {"ok": False, "status": f"could not open {arg}"}
        )
    else:
        script = (
            'on run argv\n'
            'tell application "Reminders"\n'
            "make new reminder with properties {name:item 1 of argv}\n"
            "end tell\n"
            "end run"
        )
        result = run(["osascript", "-e", script, "--", arg or ""], capture_output=True, text=True)
        outcome = (
            {"ok": True, "status": "reminder saved"}
            if result.returncode == 0
            else {"ok": False, "status": "reminder was not saved"}
        )

    log_command(outcome["ok"], line, outcome["status"])
    return outcome
