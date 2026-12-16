"""Timers that live inside the running executor. They ring on this Mac."""

from __future__ import annotations

import subprocess
import threading

from registry import SHORT_NAME, Action, CommandError, fail, ok, plain_text, register, split_fields, whole_number

MAX_TIMERS = 10
MIN_SECONDS = 5
MAX_SECONDS = 12 * 3600
SOUND = "/System/Library/Sounds/Glass.aiff"

_timers: dict[str, threading.Timer] = {}
_lock = threading.Lock()


def _schedule(delay: float, callback) -> threading.Timer:
    timer = threading.Timer(delay, callback)
    timer.daemon = True
    timer.start()
    return timer


def _ring(label: str, run=subprocess.run) -> None:
    with _lock:
        _timers.pop(label, None)
    script = "on run argv\ndisplay notification (item 1 of argv) with title \"Eve timer\"\nend run"
    run(["osascript", "-e", script, "--", f"{label} is done"], capture_output=True, text=True, timeout=10)
    run(["afplay", SOUND], capture_output=True, text=True, timeout=10)
    run(["say", f"{label} is done"], capture_output=True, text=True, timeout=20)


def _parse_start(body: str) -> str:
    seconds_raw, label = split_fields(body, 2, "START_TIMER needs seconds and a label")
    seconds = whole_number(seconds_raw, MIN_SECONDS, MAX_SECONDS, "seconds")
    label = plain_text(label, "timer label", SHORT_NAME)
    return f"{seconds} | {label}"


def _say_duration(seconds: int) -> str:
    if seconds % 3600 == 0:
        hours = seconds // 3600
        return f"{hours} hour" + ("s" if hours != 1 else "")
    if seconds % 60 == 0:
        minutes = seconds // 60
        return f"{minutes} minute" + ("s" if minutes != 1 else "")
    return f"{seconds} seconds"


def _run_start(arg: str, run) -> dict:
    seconds_raw, label = [part.strip() for part in arg.split(" | ")]
    seconds = int(seconds_raw)
    with _lock:
        if label not in _timers and len(_timers) >= MAX_TIMERS:
            return fail("too many timers are running")
        old = _timers.pop(label, None)
        if old is not None:
            old.cancel()
        _timers[label] = _schedule(seconds, lambda: _ring(label))
    return ok(f"timer {label} set for {_say_duration(seconds)}")


def _parse_cancel(body: str) -> str:
    return plain_text(body, "timer label", SHORT_NAME)


def _run_cancel(arg: str, run) -> dict:
    with _lock:
        timer = _timers.pop(arg, None)
    if timer is None:
        return fail(f"no timer named {arg}")
    timer.cancel()
    return ok(f"timer {arg} cancelled")


def _run_list(_arg: str, run) -> dict:
    with _lock:
        names = sorted(_timers)
    if not names:
        return ok("no timers are running")
    return ok(f"{len(names)} timers running: " + ", ".join(names))


def reset_for_tests() -> None:
    with _lock:
        for timer in _timers.values():
            timer.cancel()
        _timers.clear()


register(Action("START_TIMER", True, _parse_start, _run_start))
register(Action("CANCEL_TIMER", True, _parse_cancel, _run_cancel))
register(Action("LIST_TIMERS", False, lambda body: body, _run_list))
