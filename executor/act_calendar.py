"""Calendar reads: the agenda and the next event."""

from __future__ import annotations

from datetime import datetime, timedelta

from registry import (
    PLAIN_TEXT,
    Action,
    CommandError,
    clip,
    fail,
    iso_time,
    ok,
    osascript,
    register,
    split_fields,
    plain_text,
    whole_number,
)

EVENT_TITLE = PLAIN_TEXT

MAX_WINDOW_DAYS = 62
MAX_LISTED = 12

ISO_HELPERS = """
on pad2(n)
  set t to (n as integer) as text
  if (count of t) < 2 then set t to "0" & t
  return t
end pad2
on isoFromDate(d)
  return ((year of d) as text) & "-" & my pad2(month of d as integer) & "-" & my pad2(day of d) & "T" & my pad2(hours of d) & ":" & my pad2(minutes of d) & ":00"
end isoFromDate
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

# Prints one line per event: start|end|title. Every calendar is searched.
LIST_EVENTS_SCRIPT = (
    """
on run argv
  set fromDate to my dateFromIso(item 1 of argv)
  set toDate to my dateFromIso(item 2 of argv)
  set linesOut to {}
  tell application "Calendar"
    repeat with c in calendars
      set found to (every event of c whose start date is greater than or equal to fromDate and start date is less than toDate)
      repeat with e in found
        set end of linesOut to (my isoFromDate(start date of e)) & "|" & (my isoFromDate(end date of e)) & "|" & (summary of e)
      end repeat
    end repeat
  end tell
  set AppleScript's text item delimiters to linefeed
  return linesOut as text
end run
"""
    + ISO_HELPERS
)


def _now() -> datetime:
    return datetime.now()


def _fmt(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S")


def parse_events(output: str) -> list[tuple[str, str, str]]:
    events = []
    for line in output.splitlines():
        pieces = line.split("|", 2)
        if len(pieces) != 3:
            continue
        start, end, title = (piece.strip() for piece in pieces)
        if len(start) == 19 and len(end) == 19 and title:
            events.append((start, end, title))
    events.sort()
    return events


def describe(event: tuple[str, str, str]) -> str:
    start, end, title = event
    day = start[:10]
    span = f"{start[11:16]}-{end[11:16]}"
    return f"{title} on {day} {span}"


def _fetch(run, start: str, end: str):
    result = osascript(run, LIST_EVENTS_SCRIPT, start, end)
    if result.returncode != 0:
        return None
    return parse_events(result.stdout or "")


def _parse_list(body: str) -> str:
    start, end = split_fields(body, 2, "LIST_CALENDAR_EVENTS needs start and end")
    iso_time(start)
    iso_time(end)
    if start >= end:
        raise CommandError("end must be after start")
    try:
        span = datetime.fromisoformat(end) - datetime.fromisoformat(start)
    except ValueError:
        raise CommandError("that is not a real date")
    if span > timedelta(days=MAX_WINDOW_DAYS):
        raise CommandError(f"window is longer than {MAX_WINDOW_DAYS} days")
    return f"{start} | {end}"


def _run_list(arg: str, run) -> dict:
    start, end = [part.strip() for part in arg.split(" | ")]
    events = _fetch(run, start, end)
    if events is None:
        return fail("could not read the calendar")
    if not events:
        return ok("no events in that time")
    shown = [describe(event) for event in events[:MAX_LISTED]]
    extra = len(events) - len(shown)
    text = f"{len(events)} events: " + "; ".join(shown)
    if extra > 0:
        text += f"; and {extra} more"
    return ok(text)


def _run_next(_arg: str, run) -> dict:
    now = _now()
    events = _fetch(run, _fmt(now), _fmt(now + timedelta(days=30)))
    if events is None:
        return fail("could not read the calendar")
    if not events:
        return ok("no upcoming events in the next 30 days")
    return ok("next event: " + describe(events[0]))


UPDATE_EVENT_SCRIPT = (
    """
on run argv
  set eventTitle to item 1 of argv
  set oldStart to my dateFromIso(item 2 of argv)
  set newTitle to item 3 of argv
  set newStart to my dateFromIso(item 4 of argv)
  set newEnd to my dateFromIso(item 5 of argv)
  set changed to 0
  tell application "Calendar"
    repeat with c in calendars
      try
        set candidates to (every event of c whose summary is eventTitle)
        repeat with e in candidates
          set s to start date of e
          if (year of s = year of oldStart) and (month of s as integer = month of oldStart as integer) and (day of s = day of oldStart) and (hours of s = hours of oldStart) and (minutes of s = minutes of oldStart) then
            set start date of e to newStart
            set end date of e to newEnd
            set summary of e to newTitle
            set changed to changed + 1
          end if
        end repeat
      end try
    end repeat
    activate
  end tell
  if changed is 0 then return "missing"
  return "updated"
end run
"""
    + ISO_HELPERS
)


def _parse_update(body: str) -> str:
    fields = split_fields(
        body, 5, "UPDATE_CALENDAR_EVENT needs title, old start, new title, new start, and new end"
    )
    title = plain_text(fields[0], "event title", EVENT_TITLE)
    new_title = plain_text(fields[2], "new event title", EVENT_TITLE)
    old_start, new_start, new_end = fields[1], fields[3], fields[4]
    for value in (old_start, new_start, new_end):
        iso_time(value)
    if new_start >= new_end:
        raise CommandError("event end must be after start")
    return f"{title} | {old_start} | {new_title} | {new_start} | {new_end}"


def _run_update(arg: str, run) -> dict:
    fields = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, UPDATE_EVENT_SCRIPT, *fields)
    if result.returncode != 0:
        return fail("calendar event was not changed")
    if (result.stdout or "").strip() == "updated":
        return ok("calendar event updated")
    return fail("calendar event was not found")


def _parse_free(body: str) -> str:
    start, end, minutes_raw = split_fields(body, 3, "FIND_FREE_TIME needs start, end, and minutes")
    iso_time(start)
    iso_time(end)
    if start >= end:
        raise CommandError("end must be after start")
    if datetime.fromisoformat(end) - datetime.fromisoformat(start) > timedelta(days=14):
        raise CommandError("window is longer than 14 days")
    minutes = whole_number(minutes_raw, 5, 480, "minutes")
    return f"{start} | {end} | {minutes}"


def free_slots(events, start: str, end: str, minutes: int) -> list[tuple[str, str]]:
    """Gaps of at least `minutes` between start and end that no event covers."""
    cursor = datetime.fromisoformat(start)
    stop = datetime.fromisoformat(end)
    need = timedelta(minutes=minutes)
    slots = []
    for ev_start, ev_end, _title in sorted(events):
        begin = datetime.fromisoformat(ev_start)
        finish = datetime.fromisoformat(ev_end)
        if begin - cursor >= need:
            slots.append((cursor, min(begin, stop)))
        cursor = max(cursor, finish)
        if cursor >= stop:
            break
    if stop - cursor >= need:
        slots.append((cursor, stop))
    return [(a.strftime("%Y-%m-%dT%H:%M:%S"), b.strftime("%Y-%m-%dT%H:%M:%S")) for a, b in slots]


def _run_free(arg: str, run) -> dict:
    start, end, minutes_raw = [part.strip() for part in arg.split(" | ")]
    events = _fetch(run, start, end)
    if events is None:
        return fail("could not read the calendar")
    slots = free_slots(events, start, end, int(minutes_raw))
    if not slots:
        return ok(f"no free slot of {minutes_raw} minutes in that time")
    shown = [f"{a[:10]} {a[11:16]}-{b[11:16]}" for a, b in slots[:6]]
    return ok("free: " + "; ".join(shown))


register(Action("LIST_CALENDAR_EVENTS", True, _parse_list, _run_list))
register(Action("NEXT_CALENDAR_EVENT", False, lambda body: body, _run_next))
register(Action("UPDATE_CALENDAR_EVENT", True, _parse_update, _run_update))
register(Action("FIND_FREE_TIME", True, _parse_free, _run_free))


# --- default calendar, all-day, repeating, and location ---------------------------------

import state  # noqa: E402
from registry import SHORT_NAME  # noqa: E402

CALENDAR_NAME = SHORT_NAME

LIST_CALENDARS_SCRIPT = """
tell application "Calendar"
  set out to {}
  repeat with c in calendars
    set end of out to name of c
  end repeat
  set AppleScript's text item delimiters to linefeed
  return out as text
end tell
"""

CHECK_CALENDAR_SCRIPT = """
on run argv
  tell application "Calendar"
    if (exists calendar (item 1 of argv)) then return "yes"
  end tell
  return "no"
end run
"""

ALLDAY_SCRIPT = (
    """
on run argv
  set eventTitle to item 1 of argv
  set startDate to my dateFromIso((item 2 of argv) & "T00:00:00")
  set endDate to startDate + 1 * days
  tell application "Calendar"
    if (count of argv) > 2 then
      set targetCalendar to calendar (item 3 of argv)
    else
      set targetCalendar to calendar 1
    end if
    tell targetCalendar
      make new event with properties {summary:eventTitle, start date:startDate, end date:endDate, allday event:true}
    end tell
    activate
  end tell
  return "saved"
end run
"""
    + ISO_HELPERS
)

REPEATING_SCRIPT = (
    """
on run argv
  set eventTitle to item 1 of argv
  set startDate to my dateFromIso(item 2 of argv)
  set endDate to my dateFromIso(item 3 of argv)
  set alertMinutes to (item 4 of argv) as integer
  set rule to item 5 of argv
  tell application "Calendar"
    if (count of argv) > 5 then
      set targetCalendar to calendar (item 6 of argv)
    else
      set targetCalendar to calendar 1
    end if
    tell targetCalendar
      set theEvent to make new event with properties {summary:eventTitle, start date:startDate, end date:endDate, recurrence:rule}
      make new display alarm at end of display alarms of theEvent with properties {trigger interval:(-alertMinutes)}
    end tell
    activate
  end tell
  return "saved"
end run
"""
    + ISO_HELPERS
)

LOCATION_SCRIPT = (
    """
on run argv
  set eventTitle to item 1 of argv
  set oldStart to my dateFromIso(item 2 of argv)
  set theLocation to item 3 of argv
  set changed to 0
  tell application "Calendar"
    repeat with c in calendars
      try
        set candidates to (every event of c whose summary is eventTitle)
        repeat with e in candidates
          set s to start date of e
          if (year of s = year of oldStart) and (month of s as integer = month of oldStart as integer) and (day of s = day of oldStart) and (hours of s = hours of oldStart) and (minutes of s = minutes of oldStart) then
            set location of e to theLocation
            set changed to changed + 1
          end if
        end repeat
      end try
    end repeat
  end tell
  if changed is 0 then return "missing"
  return "updated"
end run
"""
    + ISO_HELPERS
)

REPEAT_RULES = {
    "daily": "FREQ=DAILY;INTERVAL=1",
    "weekly": "FREQ=WEEKLY;INTERVAL=1",
    "monthly": "FREQ=MONTHLY;INTERVAL=1",
    "yearly": "FREQ=YEARLY;INTERVAL=1",
}


def _no_args(body: str) -> str:
    return body


def _run_list_calendars(_arg: str, run) -> dict:
    result = osascript(run, LIST_CALENDARS_SCRIPT)
    if result.returncode != 0:
        return fail("could not read the calendars")
    names = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    current = state.get("default_calendar")
    text = f"{len(names)} calendars: " + ", ".join(names[:20])
    if current:
        text += f". New events go to {current}"
    return ok(text)


def _parse_calendar_name(body: str) -> str:
    return plain_text(body, "calendar name", CALENDAR_NAME)


def _run_set_default(arg: str, run) -> dict:
    check = osascript(run, CHECK_CALENDAR_SCRIPT, arg)
    if check.returncode != 0 or (check.stdout or "").strip() != "yes":
        return fail(f"no calendar named {arg}")
    state.put("default_calendar", arg)
    return ok(f"new events will go to {arg}")


def _run_clear_default(_arg: str, _run) -> dict:
    state.put("default_calendar", None)
    return ok("new events go to the first calendar again")


def _default_args() -> list[str]:
    name = state.get("default_calendar")
    return [name] if name else []


def _parse_allday(body: str) -> str:
    title, day = split_fields(body, 2, "SET_ALLDAY_EVENT needs a title and a date")
    title = plain_text(title, "event title", PLAIN_TEXT)
    iso_time(day + "T00:00:00")
    if len(day) != 10:
        raise CommandError("date must be YYYY-MM-DD")
    return f"{title} | {day}"


def _run_allday(arg: str, run) -> dict:
    title, day = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, ALLDAY_SCRIPT, title, day, *_default_args())
    return ok(f"all-day event {title} saved for {day}") if result.returncode == 0 else fail("the event was not saved")


def _parse_repeating(body: str) -> str:
    title, start, end, alert_raw, repeat = split_fields(
        body, 5, "SET_REPEATING_EVENT needs title, start, end, alert minutes, and how often"
    )
    title = plain_text(title, "event title", PLAIN_TEXT)
    iso_time(start)
    iso_time(end)
    if start >= end:
        raise CommandError("event end must be after start")
    alert = whole_number(alert_raw, 0, 1440, "alert minutes")
    if repeat not in REPEAT_RULES:
        raise CommandError("repeat must be daily, weekly, monthly, or yearly")
    return f"{title} | {start} | {end} | {alert} | {repeat}"


def _run_repeating(arg: str, run) -> dict:
    title, start, end, alert, repeat = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, REPEATING_SCRIPT, title, start, end, alert, REPEAT_RULES[repeat], *_default_args())
    return ok(f"{repeat} event {title} saved") if result.returncode == 0 else fail("the event was not saved")


def _parse_location(body: str) -> str:
    title, start, place = split_fields(body, 3, "SET_EVENT_LOCATION needs title, start, and a place")
    title = plain_text(title, "event title", PLAIN_TEXT)
    iso_time(start)
    return f"{title} | {start} | {plain_text(place, 'place', PLAIN_TEXT)}"


def _run_location(arg: str, run) -> dict:
    title, start, place = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, LOCATION_SCRIPT, title, start, place)
    if result.returncode != 0:
        return fail("the event was not changed")
    if (result.stdout or "").strip() == "updated":
        return ok(f"location of {title} set to {place}")
    return fail("calendar event was not found")


register(Action("LIST_CALENDARS", False, _no_args, _run_list_calendars))
register(Action("SET_DEFAULT_CALENDAR", True, _parse_calendar_name, _run_set_default))
register(Action("CLEAR_DEFAULT_CALENDAR", False, _no_args, _run_clear_default))
register(Action("SET_ALLDAY_EVENT", True, _parse_allday, _run_allday))
register(Action("SET_REPEATING_EVENT", True, _parse_repeating, _run_repeating))
register(Action("SET_EVENT_LOCATION", True, _parse_location, _run_location))
