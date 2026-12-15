# Calendar event command design

## Goal

Let Eve create a Calendar event with an alert from one exact Mac helper command. When the day or time is unclear, Eve asks first. Notes writing and other Mac command packs stay out of this wave.

## Current state

The Mac helper accepts four exact commands: `OPEN_CALENDAR`, `OPEN_NOTES`, `OPEN_APP <name>`, and `SET_REMINDER <text>`. The Eve server validates the same lines in `executor.command.ts`, exposes them through `run_mac_command`, and documents them in the personality instructions. `OPEN_CALENDAR` only activates the Calendar app. Reminders are created in the Reminders app, not as Calendar alerts.

## Behavior

Eve keeps `run_mac_command`. For a request such as “add lunch with Sam,” she asks for the missing day or time when it is not obvious. When she has enough detail, she sends one exact line:

```text
SET_CALENDAR_EVENT <title> | <start> | <end> | <alert_minutes>
```

Example:

```text
SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30
```

Rules for this wave:

- Title is required.
- Start and end are local times in fixed ISO form `YYYY-MM-DDTHH:MM:SS` with no timezone suffix.
- Start must be before end.
- Alert minutes is a whole number from `0` to `1440`.
- When the user does not say how early to remind, Eve uses `30`.
- The Mac helper creates the event on the default Calendar calendar, attaches that alert on the event, opens Calendar, and returns a short success or error.
- Standalone `SET_REMINDER` stays unchanged for open tasks.
- Notes writing is out of scope for this wave.

## Architecture

Voice → Realtime tool `run_mac_command` → Eve server validates the line → Mac helper runs AppleScript → Calendar stores the event with an alert → Calendar opens → short status returns to Eve.

Files that change:

- `executor/commands.py` — parse and run `SET_CALENDAR_EVENT`
- `server/src/executor.command.ts` — same validation rules as the helper
- `server/src/mac-command.ts` — tool description includes the new command
- `server/src/personality/compile.ts` — instructions list the new command
- `executor/commands.md` and `docs/user-guide.md` — document the syntax
- matching tests on the server and the helper

## Validation and security

Security stays exact verb-noun only. The shared executor token and WSS path stay required.

`SET_CALENDAR_EVENT` validation:

- four fields separated by ` | `
- title matches the existing reminder-safe character set and length
- start and end match `YYYY-MM-DDTHH:MM:SS`
- start is earlier than end
- alert minutes is an integer from `0` to `1440`
- no paths, newlines, or shell marks

Invalid lines are rejected on the server before they reach the Mac. AppleScript failure returns a short error such as “calendar event was not saved.”

## Testing

- accepted and rejected command lines on the server and the helper
- successful create path with a mocked `osascript`
- failure path when Calendar does not save
- instruction text that lists `SET_CALENDAR_EVENT`

Live check after implementation:

1. Say a clear lunch request with day and time.
2. Confirm Calendar shows the event with a 30-minute alert.
3. Say an unclear request and confirm Eve asks before creating anything.

## Out of scope

- writing notes in the Notes app
- Reminders-app alerts for calendar appointments
- choosing a non-default calendar
- recurring events, locations, invitees, and travel time
- the broader “additional commands” pack in `executor/commands.md`
