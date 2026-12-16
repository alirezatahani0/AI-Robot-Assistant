"""Calendar reads: the agenda and the next event."""

from __future__ import annotations

from datetime import datetime, timedelta

from registry import (
    Action,
    CommandError,
    clip,
    fail,
    iso_time,
    ok,
    osascript,
    register,
    split_fields,
)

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


register(Action("LIST_CALENDAR_EVENTS", True, _parse_list, _run_list))
register(Action("NEXT_CALENDAR_EVENT", False, lambda body: body, _run_next))
