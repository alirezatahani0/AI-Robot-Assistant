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

## Batch 3: calendar edits, free time, reminders

| Say | Expect |
| --- | --- |
| "Add a test meeting tomorrow at 3 pm for one hour" | Eve adds it (this is the event to edit next). |
| "Move my test meeting tomorrow from 3 pm to 4 pm" | Eve moves it. Calendar shows 4 pm to 5 pm. |
| "Rename my test meeting at 4 pm tomorrow to team sync" | The title changes to "team sync". |
| "Move my banana meeting tomorrow to 5 pm" | Eve says she could not find it. |
| "When am I free tomorrow for an hour between 9 and 5?" | Eve offers the open slots. |
| "Find me 30 free minutes this week" | Eve lists the first free slots (slow: up to about 10 seconds). |
| "What are my open reminders?" | Eve reads your open reminders. |
| "Remind me to buy tea" then "What are my reminders?" | Buy tea is in the list. |

## Batch 4: Notes

| Say | Expect |
| --- | --- |
| "Make a note called Shopping saying milk eggs and bread" | A note titled Shopping appears in Notes. |
| "Add tea to my Shopping note" | The note gets a new line with tea. |
| "Read me my Shopping note" | Eve reads the note aloud. |
| "Do I have any notes about shopping?" | Eve names the matching notes. |
| "Read my note called Banana" | Eve says there is no such note. |

## Batch 5: Mac settings and status

The first time each runs, macOS may ask for permission: allow System Events (dark mode), Accessibility (lock screen), and Screen Recording (screenshot) for the app that runs the executor (Terminal or Eve Executor).

| Say | Expect |
| --- | --- |
| "Set the Mac volume to 30" | The Mac volume drops to 30. |
| "Mute my Mac" / "Unmute my Mac" | The Mac mutes and unmutes. |
| "Turn on dark mode" / "Turn off dark mode" | The Mac appearance changes. |
| "Switch dark mode" | The appearance flips and Eve says the new state. |
| "Take a screenshot" | A PNG named "Eve screenshot ..." appears on the Desktop. |
| "How much battery do I have?" | Eve gives the percent and charging state. |
| "Is my Wi-Fi on?" | Eve says on and connected. |
| "What time is it?" | Eve says the local time. |
| "What's the weather?" | Eve gives the weather for your location. |
| "Turn off the display" | The Mac display sleeps. |
| "Lock my Mac" | The Mac locks. Try this one last. |

## Batch 6: web and music

Music control works with the Music app. Put a song in your library first.

| Say | Expect |
| --- | --- |
| "Open maps" | Apple Maps opens in the browser. |
| "Search the web for desk robot" | A Google search opens. |
| "Open https example dot com" | The browser opens example.com. |
| "What page do I have open?" | With Safari or Chrome open, Eve says the page title and address. |
| "Play some music" | The Music app starts playing. |
| "What's playing?" | Eve says the song and artist. |
| "Next song" / "Previous song" | The track changes. |
| "Pause the music" | Music pauses. |
| "Play my playlist Chill Mix" (use one of your playlists) | That playlist plays. |
| "Play my playlist Banana" | Eve says she could not play it. |

## Batch 7: contacts, messages, mail, calls

macOS asks for permission for Contacts, Messages, and Mail the first time. Test messages on yourself or a friend who expects it.

| Say | Expect |
| --- | --- |
| "What's Sam's number?" (a real contact) | Eve reads the contact's name and number. |
| "Send a message to Sam saying running late" | Eve repeats the name and message and asks you to confirm. Nothing is sent yet. |
| ...then "No, cancel" | Nothing is sent. |
| ...or "Yes, send it" | The message is sent and Eve confirms. Check the Messages app. |
| "Send a message to Banana saying hi" (not a contact) | After you confirm, Eve says no contact was found. |
| "How many unread emails do I have?" | Eve gives the count. |
| "Read my latest emails" | Eve reads sender and subject for 5 emails. |
| "Draft an email to me at your own address about lunch saying are you free on Friday" | A draft opens in Mail. It is not sent. |
| "Call Sam on FaceTime" | Eve asks for a yes, then FaceTime opens for that number. |

## Batch 8: reminders with a time, apps, clipboard, folders, briefing

| Say | Expect |
| --- | --- |
| "Remind me to call the bank tomorrow at 9:30" | A reminder with that due time appears in Reminders. |
| "Mark the call the bank reminder as done" | The reminder is ticked off. |
| "Mark the banana reminder as done" | Eve says there is no open reminder with that name. |
| "Hide Safari" / "Quit Safari" | Safari hides, then quits. |
| "What's on my clipboard?" | Eve reads what you last copied. |
| "Copy hello world to my clipboard" | Paste somewhere and check. |
| "Open my downloads folder" | Finder opens Downloads. |
| "What are my latest files on the desktop?" | Eve names the 5 newest files. |
| "How much disk space do I have?" | Eve gives free and total space. |
| "Give me my morning briefing" | Eve says the time, today's events, open reminders and the weather in a short summary. |

## If something fails

- Say "what did the Mac say?" and Eve reads the status.
- The executor window or terminal log shows each command as accepted or rejected.
- Permission errors mention what to allow in System Settings, Privacy and Security (Automation, Accessibility, Screen Recording, Contacts).
- Restart the server and the executor after any code change.

## Batch 9: calendar choice, all-day and repeating events, permissions, helper health

| Say | Expect |
| --- | --- |
| "Check my Mac permissions" | Eve says which are allowed and which are blocked, with where to fix them. |
| "Which calendars do I have?" | Eve names your calendars. |
| "Put new events in my Work calendar" (use a real calendar name) | Eve confirms. The next event you add lands in that calendar. |
| "Add an all-day event Holiday on December 24th" | An all-day event appears. |
| "Add a daily standup at 9:30 for 15 minutes" | A repeating event appears. |
| "Set the location of lunch tomorrow at noon to Cafe Roma" | The event shows the place. |
| "Delete my lunch event tomorrow at noon" | Eve repeats which event and waits for a yes before deleting. |
| "Delete the reminder buy tea" | The reminder is gone. |

Dashboard (`http://127.0.0.1:8787/dashboards/default`): a "Mac actions" list shows the last commands and results, and the header shows "mac helper: connected (N commands)".

Start at login (optional): `python3 scripts/autostart.py install`, then log out and in. `python3 scripts/autostart.py uninstall` undoes it.
