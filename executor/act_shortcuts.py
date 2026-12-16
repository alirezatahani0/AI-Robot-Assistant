"""Run named Shortcuts, and use them for Focus (macOS has no direct switch for Do Not Disturb)."""

from __future__ import annotations

from registry import SHORT_NAME, Action, CommandError, clip, fail, ok, plain_text, register

FOCUS_SHORTCUTS = {"on": "Eve Focus On", "off": "Eve Focus Off"}


def _shortcuts(run, *args: str):
    return run(["shortcuts", *args], capture_output=True, text=True, timeout=25)


def _parse_name(body: str) -> str:
    return plain_text(body, "shortcut name", SHORT_NAME)


def _run_shortcut(arg: str, run) -> dict:
    result = _shortcuts(run, "run", arg)
    if result.returncode != 0:
        return fail(f"shortcut {arg} did not run")
    output = (result.stdout or "").strip()
    return ok(f"shortcut {arg} ran" + (f": {clip(output, 300)}" if output else ""))


def _list_shortcuts(_arg: str, run) -> dict:
    result = _shortcuts(run, "list")
    if result.returncode != 0:
        return fail("could not list shortcuts")
    names = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    if not names:
        return ok("no shortcuts found")
    return ok(f"{len(names)} shortcuts: " + ", ".join(names[:30]))


def _parse_focus(body: str) -> str:
    state = body.strip()
    if state not in FOCUS_SHORTCUTS:
        raise CommandError("SET_FOCUS needs on or off")
    return state


def _run_focus(arg: str, run) -> dict:
    name = FOCUS_SHORTCUTS[arg]
    result = _shortcuts(run, "run", name)
    if result.returncode != 0:
        return fail(f"Focus did not change. Create a Shortcut named {name} that sets Do Not Disturb")
    return ok(f"Focus turned {arg}")


register(Action("RUN_SHORTCUT", True, _parse_name, _run_shortcut))
register(Action("LIST_SHORTCUTS", False, lambda body: body, _list_shortcuts))
register(Action("SET_FOCUS", True, _parse_focus, _run_focus))
