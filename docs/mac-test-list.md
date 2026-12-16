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
