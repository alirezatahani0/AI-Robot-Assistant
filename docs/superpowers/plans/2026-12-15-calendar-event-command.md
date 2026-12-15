# Calendar Event Command Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add one exact Mac helper command that creates a Calendar event with an alert and opens Calendar.

**Architecture:** Eve still calls `run_mac_command`. The server and Mac helper both accept `SET_CALENDAR_EVENT <title> | <start> | <end> | <alert_minutes>`. The helper runs AppleScript against the default Calendar calendar, attaches a display alert, opens Calendar, and returns a short status. Personality instructions tell Eve to ask when the day or time is unclear and to default the alert to 30 minutes.

**Tech Stack:** TypeScript/Vitest on the Eve server, Python unittest + AppleScript (`osascript`) on the Mac helper.

**Spec:** `docs/superpowers/specs/2026-12-15-calendar-event-command-design.md`

## Global Constraints

- Exact verb-noun command only: `SET_CALENDAR_EVENT`
- Four fields separated by ` | `
- Title uses the existing reminder-safe character set and length
- Start and end are local `YYYY-MM-DDTHH:MM:SS` with no timezone suffix
- Start must be earlier than end
- Alert minutes is an integer from `0` to `1440`
- Default alert when the user does not say how early: `30`
- Create on the default Calendar calendar, attach the alert on the event, then open Calendar
- Keep `SET_REMINDER`, `OPEN_CALENDAR`, `OPEN_NOTES`, and `OPEN_APP` unchanged
- Notes writing stays out of this wave
- Skip commits unless the user asks for one

## File map

- `server/src/executor.command.ts` — validate and normalize `SET_CALENDAR_EVENT`
- `server/tests/mac-command.test.ts` — server acceptance, rejection, and instruction coverage
- `executor/commands.py` — parse and execute `SET_CALENDAR_EVENT`
- `executor/test_commands.py` — parse success and failure cases
- `executor/test_security.py` — injection and oversized payload cases
- `server/src/mac-command.ts` — tool description
- `server/src/personality/compile.ts` — Mac action instructions
- `executor/commands.md` — command table
- `docs/user-guide.md` — user-facing Mac actions table

## Review Focus

- A title that contains `|` must be rejected, so field splitting cannot invent a false start time.
- `start == end` and `start > end` must be rejected, so Calendar never gets a zero-length or reversed event.
- `alert_minutes` of `0` must create the event with a zero-minute alert, not drop the alert field.
- An unclear spoken request must make Eve ask before calling the tool; the instruction text must say that explicitly.
- Extra spaces around ` | ` must normalize to one accepted line, so minor Realtime spacing does not reject a good event.

---

### Task 1: Validate `SET_CALENDAR_EVENT` on the server

**Files:**
- Modify: `server/src/executor.command.ts`
- Test: `server/tests/mac-command.test.ts`

**Interfaces:**
- Consumes: existing `validateExecutorCommand(line: unknown): string | null`
- Produces: accepted normalized lines such as `SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30`

- [ ] **Step 1: Write the failing tests**

Add these tests to `server/tests/mac-command.test.ts`:

```typescript
  it("accepts a normalized SET_CALENDAR_EVENT line", () => {
    const line =
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30";
    expect(validateExecutorCommand(line)).toBe(line);
    expect(
      validateExecutorCommand(
        "SET_CALENDAR_EVENT Lunch with Sam  |  2026-12-16T12:00:00  |  2026-12-16T13:00:00  |  30",
      ),
    ).toBe(line);
  });

  it("rejects unsafe or incomplete SET_CALENDAR_EVENT lines", () => {
    const bad = [
      "SET_CALENDAR_EVENT Lunch | Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T13:00:00 | 2026-12-16T12:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T12:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | -1",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 1441",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16 12:00:00 | 2026-12-16T13:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch $(whoami) | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
    ];
    for (const line of bad) {
      expect(validateExecutorCommand(line)).toBeNull();
    }
  });

  it("accepts a zero-minute calendar alert", () => {
    const line =
      "SET_CALENDAR_EVENT Standup | 2026-12-16T09:00:00 | 2026-12-16T09:15:00 | 0";
    expect(validateExecutorCommand(line)).toBe(line);
  });
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `cd /Users/alireza/Projects/Robot/server && npm test -- tests/mac-command.test.ts`

Expected: FAIL because `validateExecutorCommand` does not know `SET_CALENDAR_EVENT`.

- [ ] **Step 3: Implement server validation**

Update `server/src/executor.command.ts` so it accepts the command. Keep the existing reminder/app rules. Add helpers equivalent to:

```typescript
const EVENT_TITLE = /^[A-Za-z0-9][A-Za-z0-9 .,'!?-]{0,199}$/;
const EVENT_WHEN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/;

function parseCalendarEvent(text: string): string | null {
  if (!text.startsWith("SET_CALENDAR_EVENT ")) return null;
  const body = text.slice("SET_CALENDAR_EVENT ".length).trim();
  const parts = body.split(" | ").map((part) => part.trim());
  if (parts.length !== 4) return null;
  const [title, start, end, alertRaw] = parts;
  if (!title || !EVENT_TITLE.test(title) || unsafe(title)) return null;
  if (!EVENT_WHEN.test(start) || !EVENT_WHEN.test(end)) return null;
  if (start >= end) return null;
  if (!/^\d{1,4}$/.test(alertRaw)) return null;
  const alertMinutes = Number(alertRaw);
  if (!Number.isInteger(alertMinutes) || alertMinutes < 0 || alertMinutes > 1440) return null;
  return `SET_CALENDAR_EVENT ${title} | ${start} | ${end} | ${alertMinutes}`;
}
```

Call `parseCalendarEvent(text)` from `validateExecutorCommand` before the final `return null`.

- [ ] **Step 4: Run the tests and confirm they pass**

Run: `cd /Users/alireza/Projects/Robot/server && npm test -- tests/mac-command.test.ts`

Expected: PASS for the new cases and the existing Mac command tests.

- [ ] **Step 5: Commit**

Skip the commit. The user has not asked for a commit.

---

### Task 2: Parse and run `SET_CALENDAR_EVENT` on the Mac helper

**Files:**
- Modify: `executor/commands.py`
- Test: `executor/test_commands.py`
- Test: `executor/test_security.py`

**Interfaces:**
- Consumes: validated lines from Task 1
- Produces: `parse_command(...) -> ("SET_CALENDAR_EVENT", payload)` and `execute_command(...) -> {ok, status}`

- [ ] **Step 1: Write the failing tests**

Add to `executor/test_commands.py`:

```python
    def test_set_calendar_event_keeps_the_fields(self):
        line = (
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | "
            "2026-12-16T13:00:00 | 30"
        )
        self.assertEqual(
            parse_command(line),
            (
                "SET_CALENDAR_EVENT",
                "Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
            ),
        )

    def test_set_calendar_event_rejects_bad_fields(self):
        bad = [
            "SET_CALENDAR_EVENT Lunch | Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T13:00:00 | 2026-12-16T12:00:00 | 30",
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T12:00:00 | 30",
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 1441",
        ]
        for line in bad:
            with self.subTest(line=line):
                with self.assertRaises(CommandError):
                    parse_command(line)
```

Add to `executor/test_security.py` inside `INJECTIONS`:

```python
    "SET_CALENDAR_EVENT Lunch; rm -rf / | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
    "SET_CALENDAR_EVENT Lunch $(whoami) | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
    "SET_CALENDAR_EVENT Lunch | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30 | id",
```

Add an execute test in `executor/test_commands.py` or `executor/test_security.py`:

```python
    def test_set_calendar_event_uses_osascript_argv(self):
        from unittest.mock import Mock
        from commands import execute_command

        run = Mock(return_value=Mock(returncode=0, stdout="", stderr=""))
        line = (
            "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | "
            "2026-12-16T13:00:00 | 30"
        )
        result = execute_command(line, run=run)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "calendar event saved")
        args = run.call_args.args[0]
        self.assertEqual(args[0], "osascript")
        self.assertIn("--", args)
        self.assertEqual(
            args[args.index("--") + 1 :],
            ["Lunch with Sam", "2026-12-16T12:00:00", "2026-12-16T13:00:00", "30"],
        )
```

- [ ] **Step 2: Run the tests and confirm they fail**

Run:

```bash
cd /Users/alireza/Projects/Robot/executor
/opt/homebrew/bin/python3.14 -m unittest test_commands.ParseCommandTests.test_set_calendar_event_keeps_the_fields -v
```

Expected: FAIL because `parse_command` rejects the unknown command.

- [ ] **Step 3: Implement parse and execute**

In `executor/commands.py`:

1. Reuse the same title/when/alert rules as the server.
2. Extend `parse_command` to accept `SET_CALENDAR_EVENT ...` and return `("SET_CALENDAR_EVENT", normalized_payload)`.
3. In `execute_command`, run AppleScript with argv for title, start, end, and alert minutes. Pass values through `osascript ... --` the way `SET_REMINDER` already does. Convert each ISO stamp inside AppleScript or with a short Python helper into Calendar dates. Attach a display alarm whose trigger interval is `-alert_minutes`, then `activate` Calendar.
4. Success status: `calendar event saved`. Failure status: `calendar event was not saved`.

Use an AppleScript shape equivalent to:

```applescript
on run argv
  set eventTitle to item 1 of argv
  set startIso to item 2 of argv
  set endIso to item 3 of argv
  set alertMinutes to (item 4 of argv) as integer
  set startDate to my dateFromIso(startIso)
  set endDate to my dateFromIso(endIso)
  tell application "Calendar"
    tell calendar 1
      set theEvent to make new event with properties {summary:eventTitle, start date:startDate, end date:endDate}
      if alertMinutes ≥ 0 then
        make new display alarm at end of display alarms of theEvent with properties {trigger interval:(-alertMinutes)}
      end if
    end tell
    activate
  end tell
end run
```

Include a working `dateFromIso` handler in the same script, or build AppleScript date strings in Python and pass those four argv values instead. Prefer argv for every user-controlled string.

- [ ] **Step 4: Run the helper tests**

Run:

```bash
cd /Users/alireza/Projects/Robot/executor
/opt/homebrew/bin/python3.14 -m unittest test_commands test_security -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

Skip the commit. The user has not asked for a commit.

---

### Task 3: Teach Eve the command and update the docs

**Files:**
- Modify: `server/src/mac-command.ts`
- Modify: `server/src/personality/compile.ts`
- Modify: `executor/commands.md`
- Modify: `docs/user-guide.md`
- Test: `server/tests/mac-command.test.ts`

**Interfaces:**
- Consumes: validated `SET_CALENDAR_EVENT` from Task 1
- Produces: instruction and docs text that name the command and the ask-first rule

- [ ] **Step 1: Write the failing instruction tests**

Extend the existing instruction test in `server/tests/mac-command.test.ts`:

```typescript
    expect(text).toContain("SET_CALENDAR_EVENT");
    expect(text).toMatch(/ask/i);
    expect(text).toMatch(/30/);
```

Also assert the tool description mentions the new command:

```typescript
  it("documents SET_CALENDAR_EVENT on run_mac_command", () => {
    const tool = MAC_TOOLS.find((entry) => entry.name === "run_mac_command");
    expect(tool?.description).toContain("SET_CALENDAR_EVENT");
  });
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `cd /Users/alireza/Projects/Robot/server && npm test -- tests/mac-command.test.ts`

Expected: FAIL on the missing `SET_CALENDAR_EVENT` instruction text.

- [ ] **Step 3: Update instructions, tool text, and docs**

In `server/src/personality/compile.ts`, replace the Mac actions block with guidance equivalent to:

```typescript
    "# Mac actions",
    "You can do Mac actions on this computer. If the user asks to open Calendar, open Notes, open an app, set a reminder, or add a calendar event, say you can do it and will do it.",
    "Then call run_mac_command with the exact command: OPEN_CALENDAR, OPEN_NOTES, OPEN_APP <name>, SET_REMINDER <text>, or SET_CALENDAR_EVENT <title> | <start> | <end> | <alert_minutes>.",
    "For calendar events, ask for the day or time when it is not obvious. Use local times as YYYY-MM-DDTHH:MM:SS. If the user does not say how early to remind them, use alert_minutes 30. If they give a start time and no end time for a meal or meeting, use a one-hour end time.",
    "Confirm the Mac action only after run_mac_command returns ok=true.",
    "If the tool returns ok=false, say the Mac action did not happen.",
```

In `server/src/mac-command.ts`, update the tool description and parameter example so they include `SET_CALENDAR_EVENT`.

In `executor/commands.md`, move `SET_CALENDAR_EVENT` into the implemented first-commands table with the four-field syntax and an example.

In `docs/user-guide.md`, add a row for `SET_CALENDAR_EVENT` in the starting Mac actions table and one short sentence that Eve asks when the time is unclear and defaults the alert to 30 minutes.

- [ ] **Step 4: Run the server Mac tests**

Run: `cd /Users/alireza/Projects/Robot/server && npm test -- tests/mac-command.test.ts`

Expected: PASS.

- [ ] **Step 5: Commit**

Skip the commit. The user has not asked for a commit.

---

### Task 4: Full suite and live check

**Files:**
- Modify: none beyond fixes found while verifying

**Interfaces:**
- Consumes: Tasks 1 to 3
- Produces: green suites and a live Calendar event when the user is ready

- [ ] **Step 1: Run the server suite**

Run: `cd /Users/alireza/Projects/Robot/server && npm test`

Expected: all tests PASS.

- [ ] **Step 2: Run the executor suites**

Run:

```bash
cd /Users/alireza/Projects/Robot/executor
/opt/homebrew/bin/python3.14 -m unittest test_commands test_security test_gui -v
```

Expected: PASS. If `test_gui` needs a display and fails for that reason only, record the failure and keep the command suites green.

- [ ] **Step 3: Dry-run one helper command only after the user is ready**

Ask the user before creating a real Calendar event. When they say ready, run:

```bash
cd /Users/alireza/Projects/Robot/executor
/opt/homebrew/bin/python3.14 - <<'PY'
from commands import execute_command
print(execute_command(
    "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30"
))
PY
```

Expected: `{ok: True, status: "calendar event saved"}` and Calendar shows the event with a 30-minute alert.

- [ ] **Step 4: Commit**

Skip the commit. The user has not asked for a commit.
