"""Helper health: which permissions macOS has granted."""

from __future__ import annotations

from registry import Action, fail, ok, osascript, register

PROBES = [
    ("Calendar", 'tell application "Calendar" to return (count of calendars) as text', "Automation"),
    ("Reminders", 'tell application "Reminders" to return (count of lists) as text', "Automation"),
    ("Notes", 'tell application "Notes" to return (count of folders) as text', "Automation"),
    ("Contacts", 'tell application "Contacts" to return (count of groups) as text', "Automation"),
    ("System Events", 'tell application "System Events" to return (count of processes) as text', "Automation"),
    (
        "Accessibility",
        'tell application "System Events" to return (UI elements enabled) as text',
        "Accessibility",
    ),
]


def check_permissions(run) -> tuple[list[str], list[str]]:
    allowed: list[str] = []
    blocked: list[str] = []
    for name, script, where in PROBES:
        result = osascript(run, script)
        text = (result.stdout or "").strip().lower()
        good = result.returncode == 0 and text != "false"
        (allowed if good else blocked).append(name if good else f"{name} ({where})")
    return allowed, blocked


def _run_check(_arg: str, run) -> dict:
    allowed, blocked = check_permissions(run)
    if not blocked:
        return ok("all permissions are granted: " + ", ".join(allowed))
    text = "blocked: " + ", ".join(blocked) + ". Allow them in System Settings, Privacy and Security"
    if allowed:
        text += ". Allowed: " + ", ".join(allowed)
    return fail(text)


register(Action("CHECK_PERMISSIONS", False, lambda body: body, _run_check))
