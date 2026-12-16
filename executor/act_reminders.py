"""Reminders reads."""

from __future__ import annotations

from registry import Action, fail, ok, osascript, register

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
