"""Open web pages, search the web, and read the front browser tab."""

from __future__ import annotations

import re
import urllib.parse

from registry import Action, CommandError, fail, ok, osascript, plain_text, register

# https only, a plain host name, no user info, and a short path made of safe characters.
URL = re.compile(r"^https://[A-Za-z0-9](?:[A-Za-z0-9.-]{0,120})(?::\d{2,5})?(?:/[A-Za-z0-9._~%/?=&#+:,-]{0,150})?$")

SITES = {
    "calendar": "https://calendar.google.com",
    "mail": "https://mail.google.com",
    "maps": "https://maps.apple.com",
    "news": "https://news.google.com",
    "weather": "https://weather.com",
}

TAB_SCRIPT = """
if application "Safari" is running then
  tell application "Safari"
    if (count of documents) > 0 then return (name of front document) & " | " & (URL of front document)
  end tell
end if
if application "Google Chrome" is running then
  tell application "Google Chrome"
    if (count of windows) > 0 then return (title of active tab of front window) & " | " & (URL of active tab of front window)
  end tell
end if
return "none"
"""


def _parse_url(body: str) -> str:
    url = body.strip()
    if len(url) > 200 or not URL.fullmatch(url) or ".." in url.split("?", 1)[0]:
        raise CommandError("only plain https addresses are allowed")
    return url


def _open(run, url: str):
    return run(["open", url], capture_output=True, text=True, timeout=10)


def _run_open_url(arg: str, run) -> dict:
    host = urllib.parse.urlsplit(arg).hostname or arg
    return ok(f"opened {host}") if _open(run, arg).returncode == 0 else fail("could not open the page")


def _parse_query(body: str) -> str:
    return plain_text(body, "search words")


def _run_search(arg: str, run) -> dict:
    url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(arg)
    return ok(f"searching the web for {arg}") if _open(run, url).returncode == 0 else fail("could not open the search")


def _parse_site(body: str) -> str:
    name = body.strip()
    if name not in SITES:
        raise CommandError("site must be one of " + ", ".join(sorted(SITES)))
    return name


def _run_site(arg: str, run) -> dict:
    return ok(f"opened {arg}") if _open(run, SITES[arg]).returncode == 0 else fail(f"could not open {arg}")


def _run_tab(_arg: str, run) -> dict:
    result = osascript(run, TAB_SCRIPT)
    if result.returncode != 0:
        return fail("could not read the browser")
    text = (result.stdout or "").strip()
    if not text or text == "none":
        return ok("no browser tab is open")
    return ok("current tab: " + text)


register(Action("OPEN_URL", True, _parse_url, _run_open_url))
register(Action("SEARCH_WEB", True, _parse_query, _run_search))
register(Action("OPEN_SITE", True, _parse_site, _run_site))
register(Action("GET_TAB", False, lambda body: body, _run_tab))
