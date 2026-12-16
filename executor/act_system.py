"""Mac settings and status: volume, dark mode, lock, screenshot, battery, Wi-Fi, time, weather."""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from registry import Action, CommandError, clip, fail, ok, osascript, register, whole_number

TIMEOUT = 10

VOLUME_SCRIPT = "on run argv\nset volume output volume ((item 1 of argv) as integer)\nend run"
MUTE_SCRIPT = "on run argv\nset volume output muted ((item 1 of argv) is \"on\")\nend run"
DARK_SCRIPT = (
    "on run argv\n"
    'tell application "System Events" to tell appearance preferences to set dark mode to ((item 1 of argv) is "on")\n'
    "end run"
)
TOGGLE_DARK_SCRIPT = (
    'tell application "System Events" to tell appearance preferences\n'
    "set dark mode to not dark mode\n"
    "return dark mode\n"
    "end tell"
)
LOCK_SCRIPT = 'tell application "System Events" to keystroke "q" using {control down, command down}'


def _now() -> datetime:
    return datetime.now()


def _fetch_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "eve-executor"})
    with urllib.request.urlopen(request, timeout=8) as response:  # nosec - fixed https host
        return response.read(2000).decode("utf-8", "replace")


def _on_off(body: str) -> str:
    state = body.strip()
    if state not in ("on", "off"):
        raise CommandError("state must be on or off")
    return state


def _run_quiet(run, argv: list[str]):
    return run(argv, capture_output=True, text=True, timeout=TIMEOUT)


def _set_volume(arg: str, run) -> dict:
    result = osascript(run, VOLUME_SCRIPT, arg)
    return ok(f"volume set to {arg}") if result.returncode == 0 else fail("volume was not changed")


def _parse_volume(body: str) -> str:
    return str(whole_number(body.strip(), 0, 100, "volume"))


def _mute(arg: str, run) -> dict:
    result = osascript(run, MUTE_SCRIPT, arg)
    if result.returncode != 0:
        return fail("mute was not changed")
    return ok("Mac is muted" if arg == "on" else "Mac is unmuted")


def _dark(arg: str, run) -> dict:
    result = osascript(run, DARK_SCRIPT, arg)
    if result.returncode != 0:
        return fail("dark mode was not changed. Allow System Events control in Privacy settings")
    return ok(f"dark mode {arg}")


def _toggle_dark(_arg: str, run) -> dict:
    result = osascript(run, TOGGLE_DARK_SCRIPT)
    if result.returncode != 0:
        return fail("dark mode was not changed. Allow System Events control in Privacy settings")
    now_dark = (result.stdout or "").strip().lower() == "true"
    return ok("dark mode on" if now_dark else "dark mode off")


def _lock(_arg: str, run) -> dict:
    result = osascript(run, LOCK_SCRIPT)
    if result.returncode != 0:
        return fail("the screen was not locked. Allow Accessibility control in Privacy settings")
    return ok("screen locked")


def _sleep_display(_arg: str, run) -> dict:
    result = _run_quiet(run, ["pmset", "displaysleepnow"])
    return ok("display asleep") if result.returncode == 0 else fail("display did not sleep")


def _screenshot(_arg: str, run) -> dict:
    stamp = _now().strftime("%Y-%m-%d %H.%M.%S")
    path = Path.home() / "Desktop" / f"Eve screenshot {stamp}.png"
    result = _run_quiet(run, ["screencapture", "-x", str(path)])
    if result.returncode != 0:
        return fail("screenshot failed. Allow Screen Recording in Privacy settings")
    return ok("screenshot saved to the Desktop")


BATTERY = re.compile(r"(\d{1,3})%;\s*([A-Za-z ]+?);(?:\s*([0-9]+:[0-9]{2}) remaining)?")


def parse_battery(text: str) -> str | None:
    match = BATTERY.search(text)
    if not match:
        return None
    level, state, remaining = match.groups()
    text_out = f"battery {level} percent, {state.strip().lower()}"
    if remaining:
        text_out += f", {remaining} remaining"
    return text_out


def _battery(_arg: str, run) -> dict:
    result = _run_quiet(run, ["pmset", "-g", "batt"])
    if result.returncode != 0:
        return fail("could not read the battery")
    parsed = parse_battery(result.stdout or "")
    return ok(parsed) if parsed else ok("this Mac has no battery")


def _wifi(_arg: str, run) -> dict:
    power = _run_quiet(run, ["networksetup", "-getairportpower", "en0"])
    if power.returncode != 0:
        return fail("could not read Wi-Fi")
    if "On" not in (power.stdout or ""):
        return ok("Wi-Fi is off")
    address = _run_quiet(run, ["ipconfig", "getifaddr", "en0"])
    connected = address.returncode == 0 and (address.stdout or "").strip() != ""
    return ok("Wi-Fi is on and connected" if connected else "Wi-Fi is on but not connected")


def _time(_arg: str, _run) -> dict:
    moment = _now()
    return ok(moment.strftime("it is %H:%M on %A, %d %B %Y"))


def _weather(_arg: str, _run) -> dict:
    try:
        text = _fetch_text("https://wttr.in/?format=" + urllib.parse.quote("%l: %C, %t, wind %w"))
    except Exception:
        return fail("could not get the weather")
    text = " ".join(text.split())
    if not text or "Unknown location" in text or "<" in text:
        return fail("could not get the weather")
    return ok("weather " + clip(text, 200))


def _no_args(body: str) -> str:
    return body


register(Action("SET_VOLUME", True, _parse_volume, _set_volume))
register(Action("MUTE", True, _on_off, _mute))
register(Action("SET_DARKMODE", True, _on_off, _dark))
register(Action("TOGGLE_DARKMODE", False, _no_args, _toggle_dark))
register(Action("LOCK_SCREEN", False, _no_args, _lock))
register(Action("SLEEP_DISPLAY", False, _no_args, _sleep_display))
register(Action("TAKE_SCREENSHOT", False, _no_args, _screenshot))
register(Action("GET_BATTERY", False, _no_args, _battery))
register(Action("GET_WIFI", False, _no_args, _wifi))
register(Action("GET_TIME", False, _no_args, _time))
register(Action("GET_WEATHER", False, _no_args, _weather))
