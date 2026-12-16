"""Contacts, Messages, Mail, and FaceTime. Messages and calls are only sent after a spoken yes."""

from __future__ import annotations

import re

from registry import (
    PLAIN_TEXT,
    Action,
    CommandError,
    clip,
    fail,
    ok,
    osascript,
    plain_text,
    register,
    split_fields,
)

PHONE = re.compile(r"^\+?[0-9]{6,15}$")
EMAIL = re.compile(r"^[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,120}\.[A-Za-z]{2,24}$")

FIND_CONTACT_SCRIPT = """
on run argv
  set q to item 1 of argv
  set out to {}
  tell application "Contacts"
    set found to (every person whose name contains q)
    repeat with p in found
      set detail to ""
      if (count of phones of p) > 0 then set detail to value of item 1 of phones of p
      if detail is "" and (count of emails of p) > 0 then set detail to value of item 1 of emails of p
      set end of out to (name of p) & ": " & detail
      if (count of out) is 5 then exit repeat
    end repeat
  end tell
  set AppleScript's text item delimiters to linefeed
  return out as text
end run
"""

SEND_MESSAGE_SCRIPT = """
on run argv
  set who to item 1 of argv
  set theText to item 2 of argv
  set kind to item 3 of argv
  set handle to who
  if kind is "name" then
    tell application "Contacts"
      set found to (every person whose name is who)
      if (count of found) is 0 then return "nocontact"
      set p to item 1 of found
      if (count of phones of p) > 0 then
        set handle to value of item 1 of phones of p
      else if (count of emails of p) > 0 then
        set handle to value of item 1 of emails of p
      else
        return "nocontact"
      end if
    end tell
  end if
  tell application "Messages"
    set svc to 1st account whose service type = iMessage
    set target to participant handle of svc
    send theText to target
  end tell
  return "sent"
end run
"""

UNREAD_SCRIPT = 'tell application "Mail" to return unread count of inbox'

LIST_MAIL_SCRIPT = """
tell application "Mail"
  set out to {}
  set total to count of messages of inbox
  if total > 5 then set total to 5
  repeat with i from 1 to total
    set m to message i of inbox
    set end of out to (sender of m) & " - " & (subject of m)
  end repeat
  set AppleScript's text item delimiters to linefeed
  return out as text
end tell
"""

DRAFT_MAIL_SCRIPT = """
on run argv
  tell application "Mail"
    set msg to make new outgoing message with properties {subject:(item 2 of argv), content:(item 3 of argv), visible:true}
    tell msg to make new to recipient with properties {address:(item 1 of argv)}
    activate
  end tell
  return "drafted"
end run
"""


def _handle(value: str) -> str:
    if PHONE.fullmatch(value) or EMAIL.fullmatch(value):
        return value
    raise CommandError("needs a phone number or email address")


def _parse_find(body: str) -> str:
    return plain_text(body, "contact name")


def _run_find(arg: str, run) -> dict:
    result = osascript(run, FIND_CONTACT_SCRIPT, arg)
    if result.returncode != 0:
        return fail("could not read contacts")
    people = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not people:
        return ok(f"no contact matches {arg}")
    return ok("; ".join(people))


def _parse_send(body: str) -> str:
    who, text = split_fields(body, 2, "SEND_MESSAGE needs a recipient and text")
    if not (PHONE.fullmatch(who) or EMAIL.fullmatch(who)):
        who = plain_text(who, "recipient")
    return f"{who} | {plain_text(text, 'message text')}"


def _run_send(arg: str, run) -> dict:
    who, text = [part.strip() for part in arg.split(" | ")]
    kind = "handle" if (PHONE.fullmatch(who) or EMAIL.fullmatch(who)) else "name"
    result = osascript(run, SEND_MESSAGE_SCRIPT, who, text, kind)
    if result.returncode != 0:
        return fail("the message was not sent")
    outcome = (result.stdout or "").strip()
    if outcome == "sent":
        return ok(f"message sent to {who}")
    if outcome == "nocontact":
        return fail(f"no contact or number found for {who}")
    return fail("the message was not sent")


def _run_unread(_arg: str, run) -> dict:
    result = osascript(run, UNREAD_SCRIPT)
    count = (result.stdout or "").strip()
    if result.returncode != 0 or not count.isdigit():
        return fail("could not read Mail")
    return ok(f"{count} unread emails")


def _run_list_mail(_arg: str, run) -> dict:
    result = osascript(run, LIST_MAIL_SCRIPT)
    if result.returncode != 0:
        return fail("could not read Mail")
    rows = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not rows:
        return ok("the inbox is empty")
    return ok("latest mail: " + clip("; ".join(rows), 600))


def _parse_draft(body: str) -> str:
    to, subject, text = split_fields(body, 3, "DRAFT_MAIL needs an address, subject, and text")
    if not EMAIL.fullmatch(to):
        raise CommandError("needs an email address")
    return f"{to} | {plain_text(subject, 'subject')} | {plain_text(text, 'mail text')}"


def _run_draft(arg: str, run) -> dict:
    to, subject, text = [part.strip() for part in arg.split(" | ")]
    result = osascript(run, DRAFT_MAIL_SCRIPT, to, subject, text)
    if result.returncode != 0:
        return fail("the draft was not made")
    return ok(f"draft to {to} is open in Mail, not sent")


def _parse_call(body: str) -> str:
    return _handle(body.strip())


def _run_call(arg: str, run) -> dict:
    result = run(["open", f"facetime://{arg}"], capture_output=True, text=True, timeout=10)
    return ok(f"FaceTime is calling {arg}") if result.returncode == 0 else fail("the call did not start")


def _no_args(body: str) -> str:
    return body


register(Action("FIND_CONTACT", True, _parse_find, _run_find))
register(Action("SEND_MESSAGE", True, _parse_send, _run_send))
register(Action("COUNT_UNREAD_MAIL", False, _no_args, _run_unread))
register(Action("LIST_MAIL", False, _no_args, _run_list_mail))
register(Action("DRAFT_MAIL", True, _parse_draft, _run_draft))
register(Action("START_CALL", True, _parse_call, _run_call))
