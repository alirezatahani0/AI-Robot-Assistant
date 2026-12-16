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
