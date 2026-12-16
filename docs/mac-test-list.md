# Mac actions: things to say to Eve

Touch the pad, wait for the listening face, then speak. Eve should do the action and say the result in your language. Restart the server and the Mac executor first (`npm start` in `server`, and `python3 executor/eve_executor.py --no-gui`). Both keep old code until they restart.

If a command does not do anything, say "what did the Mac say?" and Eve reads back the status.

## Batch 1: calendar reads

| Say | Expect |
| --- | --- |
| "What's on my calendar today?" | Eve says she is checking, then lists today's events with times. |
| "What's on my calendar tomorrow?" | Tomorrow's events. |
| "What do I have this week?" | Up to 12 events, with "and N more" when there are more. |
| "When is my next meeting?" | The next event with its day and time. |
| "Am I free on Sunday?" | Eve lists Sunday's events, or says nothing is planned. |

Notes: the first read after a restart is slow (up to about 10 seconds). Calendar asks for permission once, so allow it when the prompt appears.

## Batch 2: Shortcuts, Focus, and timers

Focus needs a one-time setup. In the Shortcuts app, create two Shortcuts: `Eve Focus On` (action "Set Focus", Do Not Disturb, turn on) and `Eve Focus Off` (same action, turn off).

| Say | Expect |
| --- | --- |
| "What shortcuts do I have?" | Eve names some of your Shortcuts. |
| "Run my Track water shortcut" (use any real Shortcut name) | The Shortcut runs, and Eve says it ran. |
| "Run the shortcut Banana split" | Eve says it did not run (no such Shortcut). |
| "Turn on Do Not Disturb" | Do Not Disturb turns on. Without the two Shortcuts, Eve tells you the name to create. |
| "Turn off Do Not Disturb" | Do Not Disturb turns off. |
| "Set a timer for 10 seconds called test" | Eve confirms. After 10 seconds the Mac shows a notification, plays a sound, and says "test is done". |
| "Set a 25 minute Pomodoro" | Eve confirms 25 minutes. |
| "Set a timer for 20 minutes called tea" then "What timers are running?" | Eve lists Pomodoro and tea. |
| "Cancel the tea timer" | Eve confirms, and the timer never rings. |
| "Cancel the banana timer" | Eve says there is no such timer. |
