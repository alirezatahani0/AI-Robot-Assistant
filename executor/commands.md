# Mac executor commands

The Mac helper accepts only exact commands in verb-noun form. It does not parse free-form speech. The server forwards one command line. The helper runs it and returns a short success or error.

Command names are uppercase. Parameters follow the command name, separated by spaces. Text parameters keep the rest of the line.

## First commands

These were the first actions for the Mac helper.

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Open Calendar | `OPEN_CALENDAR` | Opens the Calendar app. | None |
| Open Notes | `OPEN_NOTES` | Opens the Notes app. | None |
| Open an app | `OPEN_APP <name>` | Opens the named macOS app. | `name`: the app name, for example `Safari` or `Music` |
| Set a reminder | `SET_REMINDER <text>` | Creates a reminder with the given text. | `text`: the reminder wording |
| Set a calendar event | `SET_CALENDAR_EVENT <title> \| <start> \| <end> \| <alert_minutes>` | Creates a Calendar event with an alert and opens Calendar. | `title`: event name. `start` and `end`: local `YYYY-MM-DDTHH:MM:SS`. `alert_minutes`: whole number from 0 to 1440 |
| Delete a calendar event | `DELETE_CALENDAR_EVENT <title> \| <start>` | Deletes a matching Calendar event and opens Calendar. | `title`: event name. `start`: local `YYYY-MM-DDTHH:MM:SS` |

Examples:

- `OPEN_CALENDAR`
- `OPEN_NOTES`
- `OPEN_APP Safari`
- `SET_REMINDER Buy tea`
- `SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30`
- `DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00`

## Read commands

These return information in the result. Eve reads the result aloud.

| Command | Syntax | What it returns | Parameters |
| --- | --- | --- | --- |
| Calendar agenda | `LIST_CALENDAR_EVENTS <start> \| <end>` | Up to 12 events in the window, in time order, across all calendars. | `start`, `end`: local `YYYY-MM-DDTHH:MM:SS`, at most 62 days apart |
| Next event | `NEXT_CALENDAR_EVENT` | The next event in the following 30 days. | None |

Calendar reads can take several seconds on a Mac with many calendars, so the server allows 30 seconds for them. Repeating events show only when Calendar lists them as their own events in the window.

## Shortcuts, Focus, and timers

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Run a Shortcut | `RUN_SHORTCUT <name>` | Runs one of your Shortcuts and returns what it prints. | `name`: the exact Shortcut name |
| List Shortcuts | `LIST_SHORTCUTS` | Returns your Shortcut names. | None |
| Focus | `SET_FOCUS <on\|off>` | Turns Do Not Disturb on or off by running the Shortcut `Eve Focus On` or `Eve Focus Off`. | `on` or `off` |
| Start a timer | `START_TIMER <seconds> \| <label>` | Starts a timer that rings on this Mac (notification, sound, and a spoken line). Reusing a label replaces that timer. Up to 10 timers. | `seconds`: 5 to 43200. `label`: a short name |
| Cancel a timer | `CANCEL_TIMER <label>` | Stops the timer with that label. | `label` |
| List timers | `LIST_TIMERS` | Returns the running timer labels. | None |

macOS has no direct switch for Do Not Disturb, so Focus needs two Shortcuts you create once in the Shortcuts app: `Eve Focus On` and `Eve Focus Off`. Each has one action, "Set Focus", set to turn Do Not Disturb on or off. Timers live in the running executor, so they stop if the executor restarts.

## Calendar edits and reminders

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Move or rename an event | `UPDATE_CALENDAR_EVENT <title> \| <old_start> \| <new_title> \| <new_start> \| <new_end>` | Finds the event by title and start, then changes its title, start, and end. | Times are local `YYYY-MM-DDTHH:MM:SS`. Use the same title to keep the name |
| Find free time | `FIND_FREE_TIME <start> \| <end> \| <minutes>` | Returns up to 6 gaps of at least that length, between the two times. | Window at most 14 days. `minutes`: 5 to 480 |
| List reminders | `LIST_REMINDERS` | Returns up to 15 open reminders. | None |

## Notes

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Create a note | `CREATE_NOTE <title> \| <text>` | Makes a new note with the title as its heading. | Plain words only. No `<`, `>`, `/`, or `\` |
| Add to a note | `APPEND_NOTE <title> \| <text>` | Adds a line to the note with that exact title. | Same limits |
| Read a note | `READ_NOTE <title>` | Returns the first 500 characters of the note. | Exact title |
| Search notes | `SEARCH_NOTES <words>` | Returns up to 10 note titles containing the words. | Searches titles only |

## Mac settings and status

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Set volume | `SET_VOLUME <level>` | Sets the Mac output volume. | `level`: 0 to 100 |
| Mute | `MUTE <on\|off>` | Mutes or unmutes the Mac. | `on` or `off` |
| Dark mode | `SET_DARKMODE <on\|off>` | Turns dark mode on or off. Needs System Events control in Privacy settings. | `on` or `off` |
| Toggle dark mode | `TOGGLE_DARKMODE` | Switches dark mode and returns the new state. | None |
| Lock screen | `LOCK_SCREEN` | Locks the Mac (Control+Command+Q). Needs Accessibility control for the app running the executor. | None |
| Sleep display | `SLEEP_DISPLAY` | Turns the display off. | None |
| Screenshot | `TAKE_SCREENSHOT` | Saves a PNG on the Desktop. Needs Screen Recording permission. | None |
| Battery | `GET_BATTERY` | Returns the charge and whether it is charging. | None |
| Wi-Fi | `GET_WIFI` | Returns whether Wi-Fi is on and connected. macOS hides the network name from scripts. | None |
| Time | `GET_TIME` | Returns the local time and date. | None |
| Weather | `GET_WEATHER` | Returns the weather for where this Mac is, from wttr.in (one web request, located by IP address). | None |

Brightness is not included. macOS has no built-in way to set it from a script.

## Web and music

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Open a URL | `OPEN_URL <url>` | Opens the address in the default browser. | A plain `https://` address |
| Search the web | `SEARCH_WEB <words>` | Opens a Google search. | Plain words |
| Open a site | `OPEN_SITE <name>` | Opens a known site. | `calendar`, `mail`, `maps`, `news`, or `weather` |
| Read the browser tab | `GET_TAB` | Returns the title and address of the front Safari or Chrome tab. | None |
| Play, pause | `PLAY_MEDIA`, `PAUSE_MEDIA` | Controls the Music app. | None |
| Skip | `NEXT_TRACK`, `PREVIOUS_TRACK` | Changes track in the Music app. | None |
| Play a playlist | `PLAY_PLAYLIST <name>` | Plays that Music playlist. | Exact playlist name |
| What is playing | `GET_NOW_PLAYING` | Returns the track and artist, or that nothing is playing. | None |

Media control covers the Music app only. Spotify is not included.

## Contacts, messages, mail, and calls

`SEND_MESSAGE` and `START_CALL` reach other people. The server refuses them unless Eve passes `confirmed: true`, and Eve is told to set that only after the user says yes out loud to the exact action.

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Find a contact | `FIND_CONTACT <name>` | Returns up to 5 matching contacts with a phone number or email. | Part of a name |
| Send a message | `SEND_MESSAGE <recipient> \| <text>` | Sends an iMessage. Needs a spoken yes. | `recipient`: a contact name, phone number, or email. `text`: plain words |
| Count unread mail | `COUNT_UNREAD_MAIL` | Returns the unread count in the Mail inbox. | None |
| Read the latest mail | `LIST_MAIL` | Returns sender and subject for the 5 newest inbox messages. | None |
| Draft an email | `DRAFT_MAIL <email> \| <subject> \| <text>` | Opens a draft in Mail. It is never sent. | An email address, subject, and plain text |
| Start a call | `START_CALL <phone or email>` | Opens FaceTime to that address. Needs a spoken yes. FaceTime may still ask you to press Call. | A phone number (digits, optional `+`) or email |

## Reminders with a time, apps, clipboard, and folders

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Reminder with a time | `SET_REMINDER_DUE <text> \| <time>` | Creates a reminder due at that local time. | `time`: `YYYY-MM-DDTHH:MM:SS` |
| Tick off a reminder | `COMPLETE_REMINDER <text>` | Marks the open reminder with that exact text as done. | Exact text |
| Quit an app | `QUIT_APP <name>` | Quits the named app. | App name |
| Hide an app | `HIDE_APP <name>` | Hides the named app's windows. Needs System Events control. | App name |
| Read the clipboard | `GET_CLIPBOARD` | Returns the first 300 characters of the clipboard. Anything copied, including a password, can be read out. | None |
| Write the clipboard | `SET_CLIPBOARD <text>` | Copies the text. | Plain words |
| Open a folder | `OPEN_FOLDER <name>` | Opens one of your common folders in Finder. | `desktop`, `documents`, `downloads`, `pictures`, `music`, `movies`, or `home` |
| Recent files | `LIST_RECENT_FILES <name>` | Returns the 5 newest files in that folder. | Same folder names |
| Disk space | `GET_DISK` | Returns free and total space. | None |

Arbitrary paths are not accepted. Only the named folders are.

A morning briefing is not a command. Eve runs `GET_TIME`, `LIST_CALENDAR_EVENTS`, `LIST_REMINDERS`, and `GET_WEATHER` one after another and summarises them.

Examples:

- `OPEN_APP Safari`
- `SET_REMINDER Buy tea`
- `SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30`
- `DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00`
- `LIST_CALENDAR_EVENTS 2026-12-17T00:00:00 | 2026-12-18T00:00:00`
- `START_TIMER 600 | Tea`
- `SET_VOLUME 40`
- `OPEN_URL https://example.com`

## Calendar choice, all-day and repeating events, and permissions

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| List calendars | `LIST_CALENDARS` | Returns your calendar names and the one new events use. | None |
| Choose the calendar | `SET_DEFAULT_CALENDAR <name>` | New events go into that calendar. Remembered between runs in `executor/state.json`. | Exact calendar name |
| Go back to the default | `CLEAR_DEFAULT_CALENDAR` | New events go to the first calendar again. | None |
| All-day event | `SET_ALLDAY_EVENT <title> \| <YYYY-MM-DD>` | Creates an all-day event. | A plain date |
| Repeating event | `SET_REPEATING_EVENT <title> \| <start> \| <end> \| <alert_minutes> \| <how_often>` | Creates an event that repeats. | `how_often`: `daily`, `weekly`, `monthly`, or `yearly` |
| Event place | `SET_EVENT_LOCATION <title> \| <start> \| <place>` | Sets the location of an existing event. | Title and start find the event |
| Delete a reminder | `DELETE_REMINDER <text>` | Deletes reminders with that exact text. | Exact text |
| Check permissions | `CHECK_PERMISSIONS` | Tests Calendar, Reminders, Notes, Contacts, System Events, and Accessibility, and names the ones macOS has blocked. | None |

`DELETE_CALENDAR_EVENT` now also needs a spoken yes, the same as sending a message.

## What the helper tells the server

When the helper connects it sends the list of commands it can run. The server uses it two ways: the dashboard shows the count, and a command the helper does not know gets a clear answer ("restart the Mac helper to load the new commands") instead of a silent failure. The server also keeps the last 50 commands with their results and shows them on the dashboard.

## Starting at login

`python3 scripts/autostart.py install` writes two launch agents (`com.eve.server` and `com.eve.executor`) that start at login and restart after a crash. `uninstall` removes them and `status` shows whether they are loaded. Logs go to `~/Library/Logs/Eve`. The agents hold no tokens: the server reads `.env`, and the helper reads `executor/config.json`.

## Result

Every command returns one short status:

- success, with a brief detail when the command returns information, such as the time or weather
- error, with a brief reason, such as an unknown command, a missing parameter, or a Mac action that failed

An unknown command, a wrong parameter, or extra words outside this list are rejected.

## Security

The Mac helper and the Eve server share a token from `executor/config.json`. The helper sends that token after it connects. The server drops the connection when the token is missing or wrong. Command requests to the server also need the Eve session header.

Only the commands listed in this file are accepted. App names may use letters, numbers, spaces, and a few simple marks. Reminder text and calendar event titles follow the same idea. Paths, shell marks, and oversized text are rejected. `OPEN_URL` accepts only plain `https://` addresses: no user name or password, no spaces or shell marks, and at most 200 characters.

The helper connects with WSS on the local executor port. A self-signed certificate encrypts the command and result traffic. Encryption does not replace the token check. A plain `ws://` connection is refused. A command sent before the token check is dropped.

## Window

Open the Mac window with `/opt/homebrew/bin/python3.14 executor/eve_executor.py`. The system Python draws a blank window on this Mac, so the launcher uses Homebrew Python with Tk 9. The window shows the server connection, the last activity time, a masked token, and the command log. Each button has a short explanation under it. Start connects to the Eve server. Stop closes that connection. Save stores the server address and token while the executor is stopped. Show token reveals the edit field. Clear log empties the window log. The shared token stays masked in the status area.
