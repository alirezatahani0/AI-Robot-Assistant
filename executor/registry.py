"""Registry of exact Mac commands. Each command declares how to check and how to run itself."""

from __future__ import annotations

import re
from datetime import datetime
from dataclasses import dataclass
from typing import Callable

MAX_STATUS = 700

EVENT_WHEN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
# Plain words only. No slashes, quotes that matter to a shell, or control marks.
PLAIN_TEXT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'!?:()-]{0,199}$")
SHORT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'+-]{0,63}$")


class CommandError(ValueError):
    pass


def reject_unsafe(value: str, label: str) -> None:
    if any(mark in value for mark in ("..", "/", "\\", "://", "\n", "\r", "\x00")):
        raise CommandError(f"{label} has unexpected content")


def plain_text(value: str, label: str, pattern: re.Pattern = PLAIN_TEXT) -> str:
    value = value.strip()
    if not value:
        raise CommandError(f"{label} is missing")
    reject_unsafe(value, label)
    if not pattern.fullmatch(value):
        raise CommandError(f"{label} is not allowed")
    return value


def split_fields(body: str, count: int, usage: str) -> list[str]:
    parts = [part.strip() for part in body.split(" | ")]
    if len(parts) != count or any(part == "" for part in parts):
        raise CommandError(usage)
    return parts


def iso_time(value: str) -> str:
    if not EVENT_WHEN.fullmatch(value):
        raise CommandError("times must be YYYY-MM-DDTHH:MM:SS")
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        raise CommandError("that is not a real date")
    return value


def whole_number(value: str, low: int, high: int, label: str) -> int:
    if not re.fullmatch(r"\d{1,5}", value):
        raise CommandError(f"{label} is not allowed")
    number = int(value)
    if number < low or number > high:
        raise CommandError(f"{label} must be {low} to {high}")
    return number


def clip(text: str, limit: int = MAX_STATUS) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


@dataclass(frozen=True)
class Action:
    name: str
    takes_args: bool
    parse: Callable[[str], str]
    run: Callable[[str, Callable], dict]


ACTIONS: dict[str, Action] = {}


def register(action: Action) -> Action:
    ACTIONS[action.name] = action
    return action


def ok(status: str) -> dict:
    return {"ok": True, "status": clip(status)}


def fail(status: str) -> dict:
    return {"ok": False, "status": clip(status)}


def osascript(run: Callable, script: str, *args: str):
    return run(
        ["osascript", "-e", script, "--", *args],
        capture_output=True,
        text=True,
        timeout=25,
    )
