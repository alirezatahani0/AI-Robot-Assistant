# Mac executor commands

The Mac helper accepts only exact commands in verb-noun form. It does not parse free-form speech. The server forwards one command line. The helper runs it and returns a short success or error.

Command names are uppercase. Parameters follow the command name, separated by spaces. Text parameters keep the rest of the line.

## First commands

These are the first actions for the Mac helper.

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

## Additional commands

These actions are defined here and are not implemented in the helper yet.

| Command | Syntax | What it does | Parameters |
| --- | --- | --- | --- |
| Open a URL | `OPEN_URL <url>` | Opens the URL in the default browser. | `url`: a full address, including `https://` |
| Open a file or folder | `OPEN_PATH <path>` | Opens a file or folder on this Mac. | `path`: an absolute path |
| Search the web | `SEARCH_WEB <query>` | Opens a web search for the query. | `query`: the search words |
| Send a message | `SEND_MESSAGE <recipient> \| <text>` | Sends a message to one recipient. | `recipient`: the contact name or address. `text`: the message. A `\|` separates the two |
| Set volume | `SET_VOLUME <level>` | Sets the Mac output volume. | `level`: a whole number from 0 to 100 |
| Set dark mode | `SET_DARKMODE <state>` | Turns dark mode on or off. | `state`: `on` or `off` |
| Toggle dark mode | `TOGGLE_DARKMODE` | Switches dark mode to the other state. | None |
| Take a screenshot | `TAKE_SCREENSHOT` | Captures the screen and saves the image. | None |
| Lock the screen | `LOCK_SCREEN` | Locks the Mac screen. | None |
| Play media | `PLAY_MEDIA` | Starts or resumes the current media. | None |
| Pause media | `PAUSE_MEDIA` | Pauses the current media. | None |
| Get the time | `GET_TIME` | Returns the current local time. | None |
| Get the weather | `GET_WEATHER` | Returns the current local weather. | None |
| Open a website | `OPEN_SITE <name>` | Opens a known website by short name. | `name`: one of `calendar`, `mail`, `maps`, `news`, `weather` |

Examples:

- `OPEN_URL https://example.com`
- `OPEN_PATH /Users/alireza/Documents`
- `SEARCH_WEB desk robot`
- `SEND_MESSAGE Sam \| Running late`
- `SET_VOLUME 40`
- `SET_DARKMODE on`
- `TOGGLE_DARKMODE`
- `TAKE_SCREENSHOT`
- `LOCK_SCREEN`
- `PLAY_MEDIA`
- `PAUSE_MEDIA`
- `GET_TIME`
- `GET_WEATHER`
- `OPEN_SITE maps`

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
