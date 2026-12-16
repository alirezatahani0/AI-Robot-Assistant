"""Reminders reads."""

from __future__ import annotations

from registry import Action, fail, iso_time, ok, osascript, plain_text, register, split_fields

MAX_LISTED = 15

LIST_REMINDERS_SCRIPT = """
on run argv
  set out to {}
  tell application "Reminders"
    set openItems to (every reminder whose completed is false)
    repeat with r in openItems
      set end of out to name of r
    end repeat
  end tell
  set AppleScript's text item delimiters to linefeed
  return out as text
end run
"""


def _run_list(_arg: str, run) -> dict:
    result = osascript(run, LIST_REMINDERS_SCRIPT)
    if result.returncode != 0:
        return fail("could not read reminders")
    names = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not names:
        return ok("no open reminders")
    shown = names[:MAX_LISTED]
    text = f"{len(names)} open reminders: " + "; ".join(shown)
    if len(names) > len(shown):
        text += f"; and {len(names) - len(shown)} more"
    return ok(text)


register(Action("LIST_REMINDERS", False, lambda body: body, _run_list))


COMPLETE_SCRIPT = """
on run argv
  set target to item 1 of argv
  set changed to 0
  tell application "Reminders"
    set found to (every reminder whose name is target and completed is false)
    repeat with r in found
      set completed of r to true
      set changed to changed + 1
    end repeat
  end tell
  if changed is 0 then return "missing"
  return "done"
end run
"""

DUE_SCRIPT = """
on run argv
  set theName to item 1 of argv
  set dueDate to my dateFromIso(item 2 of argv)
  tell application "Reminders"
    make new reminder with properties {name:theName, due date:dueDate}
  end tell
  return "saved"
end run

on dateFromIso(isoText)
  set y to (text 1 thru 4 of isoText) as integer
  set mo to (text 6 thru 7 of isoText) as integer
  set d to (text 9 thru 10 of isoText) as integer
  set h to (text 12 thru 13 of isoText) as integer
  set mi to (text 15 thru 16 of isoText) as integer
  set stamp to current date
  set day of stamp to 1
  set year of stamp to y
  set month of stamp to mo
  set day of stamp to d
  set hours of stamp to h
  set minutes of stamp to mi
  set seconds of stamp to 0
  return stamp
end dateFromIso
"""


def _parse_complete(body: str) -> str:
    return plain_text(body, "reminder text")


def _run_complete(arg: str, run) -> dict:
    result = osascript(run, COMPLETE_SCRIPT, arg)
    if result.returncode != 0:
        return fail("the reminder was not changed")
    if (result.stdout or "").strip() == "done":
        return ok(f"reminder {arg} marked done")
    return fail(f"no open reminder named {arg}")


def _parse_due(body: str) -> str:
    text, when = split_fields(body, 2, "SET_REMINDER_DUE needs text and a time")
    return f"{plain_text(text, 'reminder text')} | {iso_time(when)}"


def _run_due(arg: str, run) -> dict:
    text, when = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, DUE_SCRIPT, text, when)
    if result.returncode != 0:
        return fail("the reminder was not saved")
    return ok(f"reminder {text} saved for {when[:10]} {when[11:16]}")


register(Action("COMPLETE_REMINDER", True, _parse_complete, _run_complete))
register(Action("SET_REMINDER_DUE", True, _parse_due, _run_due))


DELETE_REMINDER_SCRIPT = """
on run argv
  set target to item 1 of argv
  set removed to 0
  tell application "Reminders"
    set found to (every reminder whose name is target)
    repeat with r in found
      delete r
      set removed to removed + 1
    end repeat
  end tell
  if removed is 0 then return "missing"
  return "deleted"
end run
"""


def _run_delete(arg: str, run) -> dict:
    result = osascript(run, DELETE_REMINDER_SCRIPT, arg)
    if result.returncode != 0:
        return fail("the reminder was not deleted")
    if (result.stdout or "").strip() == "deleted":
        return ok(f"reminder {arg} deleted")
    return fail(f"no reminder named {arg}")


register(Action("DELETE_REMINDER", True, _parse_complete, _run_delete))
