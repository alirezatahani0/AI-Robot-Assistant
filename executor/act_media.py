"""Music app control."""

from __future__ import annotations

from registry import SHORT_NAME, Action, CommandError, fail, ok, osascript, plain_text, register

CONTROL_SCRIPT = """
on run argv
  set cmd to item 1 of argv
  tell application "Music"
    if cmd is "play" then
      play
    else if cmd is "pause" then
      pause
    else if cmd is "next" then
      next track
    else if cmd is "previous" then
      previous track
    end if
  end tell
  return "done"
end run
"""

PLAYLIST_SCRIPT = """
on run argv
  tell application "Music"
    play playlist (item 1 of argv)
  end tell
  return "done"
end run
"""

NOW_PLAYING_SCRIPT = """
if application "Music" is running then
  tell application "Music"
    if player state is playing then
      return (name of current track) & " | " & (artist of current track)
    end if
  end tell
end if
return "none"
"""


def _control(command: str, message: str):
    def run_it(_arg: str, run) -> dict:
        result = osascript(run, CONTROL_SCRIPT, command)
        return ok(message) if result.returncode == 0 else fail("the Music app did not respond")

    return run_it


def _run_playlist(arg: str, run) -> dict:
    result = osascript(run, PLAYLIST_SCRIPT, arg)
    return ok(f"playing {arg}") if result.returncode == 0 else fail(f"could not play {arg}")


def _run_now_playing(_arg: str, run) -> dict:
    result = osascript(run, NOW_PLAYING_SCRIPT)
    if result.returncode != 0:
        return fail("could not read the Music app")
    text = (result.stdout or "").strip()
    if not text or text == "none":
        return ok("nothing is playing")
    title, _, artist = text.partition(" | ")
    return ok(f"now playing {title}" + (f" by {artist}" if artist else ""))


def _no_args(body: str) -> str:
    return body


register(Action("PLAY_MEDIA", False, _no_args, _control("play", "music playing")))
register(Action("PAUSE_MEDIA", False, _no_args, _control("pause", "music paused")))
register(Action("NEXT_TRACK", False, _no_args, _control("next", "skipped to the next track")))
register(Action("PREVIOUS_TRACK", False, _no_args, _control("previous", "back to the previous track")))
register(Action("PLAY_PLAYLIST", True, lambda body: plain_text(body, "playlist name", SHORT_NAME), _run_playlist))
register(Action("GET_NOW_PLAYING", False, _no_args, _run_now_playing))
