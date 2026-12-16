"""Exact Mac executor commands. No free-form parsing."""

from __future__ import annotations

import re
import subprocess
from datetime import datetime, timezone

import state
from registry import ACTIONS, CommandError, fail
import act_calendar  # noqa: F401  (each of these registers its commands)
import act_admin  # noqa: F401
import act_comms  # noqa: F401
import act_media  # noqa: F401
import act_misc  # noqa: F401
import act_notes  # noqa: F401
import act_reminders  # noqa: F401
import act_shortcuts  # noqa: F401
import act_system  # noqa: F401
import act_web  # noqa: F401
import act_timers  # noqa: F401

APP_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'+-]{0,63}$")
REMINDER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'!?-]{0,199}$")
EVENT_TITLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'!?-]{0,199}$")
EVENT_WHEN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
MAX_COMMAND = 240

DATE_FROM_ISO = """
on dateFromIso(isoText)
  set y to (text 1 thru 4 of isoText) as integer
  set mo to (text 6 thru 7 of isoText) as integer
  set d to (text 9 thru 10 of isoText) as integer
  set h to (text 12 thru 13 of isoText) as integer
  set mi to (text 15 thru 16 of isoText) as integer
  set s to (text 18 thru 19 of isoText) as integer
  set stamp to current date
  set day of stamp to 1
  set year of stamp to y
  set month of stamp to mo
  set day of stamp to d
  set hours of stamp to h
  set minutes of stamp to mi
  set seconds of stamp to s
  return stamp
end dateFromIso
"""

CALENDAR_EVENT_SCRIPT = """
on run argv
  set eventTitle to item 1 of argv
  set startIso to item 2 of argv
  set endIso to item 3 of argv
  set alertMinutes to (item 4 of argv) as integer
  set startDate to my dateFromIso(startIso)
  set endDate to my dateFromIso(endIso)
  tell application "Calendar"
    if (count of argv) > 4 then
      set targetCalendar to calendar (item 5 of argv)
    else
      set targetCalendar to calendar 1
    end if
    tell targetCalendar
      set theEvent to make new event with properties {summary:eventTitle, start date:startDate, end date:endDate}
      make new display alarm at end of display alarms of theEvent with properties {trigger interval:(-alertMinutes)}
    end tell
    activate
  end tell
end run
""" + DATE_FROM_ISO

CALENDAR_DELETE_SCRIPT = """
on run argv
  set eventTitle to item 1 of argv
  set startIso to item 2 of argv
  set startDate to my dateFromIso(startIso)
  set deletedCount to 0
  tell application "Calendar"
    repeat with c in calendars
      try
        set candidates to (every event of c whose summary is eventTitle)
        set doomed to {}
        repeat with e in candidates
          set s to start date of e
          if (year of s = year of startDate) and (month of s as integer = month of startDate as integer) and (day of s = day of startDate) and (hours of s = hours of startDate) and (minutes of s = minutes of startDate) then
            set end of doomed to contents of e
          end if
        end repeat
        repeat with e in doomed
          delete e
          set deletedCount to deletedCount + 1
        end repeat
      end try
    end repeat
    activate
  end tell
  if deletedCount is 0 then
    return "missing"
  end if
  return "deleted"
end run
""" + DATE_FROM_ISO


def _reject_unsafe(value: str, label: str) -> None:
    if any(mark in value for mark in ("..", "/", "\\", "://", "\n", "\r")):
        raise CommandError(f"{label} has unexpected content")


def _parse_event_title(title: str, label: str) -> str:
    if not title:
        raise CommandError(label)
    _reject_unsafe(title, "event title")
    if not EVENT_TITLE.fullmatch(title):
        raise CommandError("event title is not allowed")
    return title


def _parse_calendar_event_payload(body: str) -> str:
    parts = [part.strip() for part in body.split(" | ")]
    if len(parts) != 4:
        raise CommandError("SET_CALENDAR_EVENT needs title, start, end, and alert minutes")
    title, start, end, alert_raw = parts
    title = _parse_event_title(title, "SET_CALENDAR_EVENT needs a title")
    if not EVENT_WHEN.fullmatch(start) or not EVENT_WHEN.fullmatch(end):
        raise CommandError("event times must be YYYY-MM-DDTHH:MM:SS")
    if start >= end:
        raise CommandError("event end must be after start")
    if not re.fullmatch(r"\d{1,4}", alert_raw):
        raise CommandError("alert minutes is not allowed")
    alert_minutes = int(alert_raw)
    if alert_minutes < 0 or alert_minutes > 1440:
        raise CommandError("alert minutes is not allowed")
    return f"{title} | {start} | {end} | {alert_minutes}"


def _parse_calendar_delete_payload(body: str) -> str:
    parts = [part.strip() for part in body.split(" | ")]
    if len(parts) != 2:
        raise CommandError("DELETE_CALENDAR_EVENT needs title and start")
    title, start = parts
    title = _parse_event_title(title, "DELETE_CALENDAR_EVENT needs a title")
    if not EVENT_WHEN.fullmatch(start):
        raise CommandError("event times must be YYYY-MM-DDTHH:MM:SS")
    return f"{title} | {start}"


def supported_commands() -> list[str]:
    built_in = ["OPEN_CALENDAR", "OPEN_NOTES", "OPEN_APP", "SET_REMINDER", "SET_CALENDAR_EVENT", "DELETE_CALENDAR_EVENT"]
    return sorted(set(built_in) | set(ACTIONS))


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
    if text.startswith("SET_CALENDAR_EVENT "):
        body = text[len("SET_CALENDAR_EVENT ") :].strip()
        if not body:
            raise CommandError("SET_CALENDAR_EVENT needs title, start, end, and alert minutes")
        return "SET_CALENDAR_EVENT", _parse_calendar_event_payload(body)
    if text.startswith("DELETE_CALENDAR_EVENT "):
        body = text[len("DELETE_CALENDAR_EVENT ") :].strip()
        if not body:
            raise CommandError("DELETE_CALENDAR_EVENT needs title and start")
        return "DELETE_CALENDAR_EVENT", _parse_calendar_delete_payload(body)
    name, _, rest = text.partition(" ")
    action = ACTIONS.get(name)
    if action is not None:
        if not action.takes_args:
            if rest.strip():
                raise CommandError(f"{name} takes no parameters")
            return name, None
        if not rest.strip():
            raise CommandError(f"{name} needs parameters")
        return name, action.parse(rest.strip())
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
    elif verb == "SET_CALENDAR_EVENT":
        title, start, end, alert_minutes = [part.strip() for part in (arg or "").split(" | ")]
        default_calendar = state.get("default_calendar")
        extra = [default_calendar] if default_calendar else []
        result = run(
            ["osascript", "-e", CALENDAR_EVENT_SCRIPT, "--", title, start, end, alert_minutes, *extra],
            capture_output=True,
            text=True,
        )
        outcome = (
            {"ok": True, "status": "calendar event saved"}
            if result.returncode == 0
            else {"ok": False, "status": "calendar event was not saved"}
        )
    elif verb == "DELETE_CALENDAR_EVENT":
        title, start = [part.strip() for part in (arg or "").split(" | ")]
        result = run(
            ["osascript", "-e", CALENDAR_DELETE_SCRIPT, "--", title, start],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            outcome = {"ok": False, "status": "calendar event was not deleted"}
        elif (result.stdout or "").strip() == "deleted":
            outcome = {"ok": True, "status": "calendar event deleted"}
        else:
            outcome = {"ok": False, "status": "calendar event was not found"}
    elif verb in ACTIONS:
        try:
            outcome = ACTIONS[verb].run(arg or "", run)
        except subprocess.TimeoutExpired:
            outcome = fail(f"{verb} took too long")
        except Exception as err:  # a broken action must not stop the executor
            outcome = fail(f"{verb} failed: {type(err).__name__}")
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
