"""Notes: create, add to, read, and search."""

from __future__ import annotations

from registry import PLAIN_TEXT, Action, clip, fail, ok, osascript, plain_text, register, split_fields

CREATE_NOTE_SCRIPT = """
on run argv
  set noteTitle to item 1 of argv
  set noteText to item 2 of argv
  tell application "Notes"
    make new note with properties {body:"<div><h1>" & noteTitle & "</h1></div><div>" & noteText & "</div>"}
  end tell
  return "created"
end run
"""

APPEND_NOTE_SCRIPT = """
on run argv
  set noteTitle to item 1 of argv
  set noteText to item 2 of argv
  tell application "Notes"
    set matches to (every note whose name is noteTitle)
    if (count of matches) is 0 then return "missing"
    set n to item 1 of matches
    set body of n to (body of n) & "<div>" & noteText & "</div>"
  end tell
  return "appended"
end run
"""

READ_NOTE_SCRIPT = """
on run argv
  set noteTitle to item 1 of argv
  tell application "Notes"
    set matches to (every note whose name is noteTitle)
    if (count of matches) is 0 then return "missing"
    return plaintext of (item 1 of matches)
  end tell
end run
"""

SEARCH_NOTES_SCRIPT = """
on run argv
  set q to item 1 of argv
  set out to {}
  tell application "Notes"
    set matches to (every note whose name contains q)
    repeat with n in matches
      set end of out to name of n
    end repeat
  end tell
  set AppleScript's text item delimiters to linefeed
  return out as text
end run
"""


def _parse_create(body: str) -> str:
    title, text = split_fields(body, 2, "CREATE_NOTE needs a title and text")
    return f"{plain_text(title, 'note title')} | {plain_text(text, 'note text')}"


def _run_create(arg: str, run) -> dict:
    title, text = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, CREATE_NOTE_SCRIPT, title, text)
    if result.returncode != 0:
        return fail("note was not saved")
    return ok(f"note {title} saved")


def _parse_append(body: str) -> str:
    title, text = split_fields(body, 2, "APPEND_NOTE needs a title and text")
    return f"{plain_text(title, 'note title')} | {plain_text(text, 'note text')}"


def _run_append(arg: str, run) -> dict:
    title, text = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, APPEND_NOTE_SCRIPT, title, text)
    if result.returncode != 0:
        return fail("note was not changed")
    if (result.stdout or "").strip() == "appended":
        return ok(f"added to note {title}")
    return fail(f"no note named {title}")


def _parse_title(body: str) -> str:
    return plain_text(body, "note title", PLAIN_TEXT)


def _run_read(arg: str, run) -> dict:
    result = osascript(run, READ_NOTE_SCRIPT, arg)
    if result.returncode != 0:
        return fail("could not read the note")
    text = (result.stdout or "").strip()
    if text == "missing":
        return fail(f"no note named {arg}")
    return ok(f"note {arg}: " + clip(" ".join(text.split()), 500))


def _run_search(arg: str, run) -> dict:
    result = osascript(run, SEARCH_NOTES_SCRIPT, arg)
    if result.returncode != 0:
        return fail("could not search notes")
    names = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not names:
        return ok("no notes match")
    shown = names[:10]
    text = f"{len(names)} notes: " + "; ".join(shown)
    if len(names) > len(shown):
        text += f"; and {len(names) - len(shown)} more"
    return ok(text)


register(Action("CREATE_NOTE", True, _parse_create, _run_create))
register(Action("APPEND_NOTE", True, _parse_append, _run_append))
register(Action("READ_NOTE", True, _parse_title, _run_read))
register(Action("SEARCH_NOTES", True, _parse_title, _run_search))
