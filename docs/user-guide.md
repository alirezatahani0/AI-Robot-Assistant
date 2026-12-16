# EVE user guide

Looking for the friendly, illustrated version with every feature and example? Open [EVE-User-Guide.pdf](EVE-User-Guide.pdf). Rebuild it with `python3 docs/guide/build.py`.

This guide explains how to talk to EVE, how to set a personality trait to an exact number, and what you should hear and see afterward.

EVE is the desk robot. You speak to her after touching the pad. The server stores her personality and uses those numbers on every reply.

## What you need running

1. The ESP32 robot is powered and on the same Wi-Fi as the Mac.
2. MongoDB is running on the Mac.
3. The EVE server is running: `cd server && npm start`.
4. `ROBOT_TOKEN` in the repo `.env` matches `ROBOT_TOKEN` in the robot's `secrets.h`.
5. The robot microphone is available. This version listens with the robot mic.

The robot finds the server and connects by itself, so there is no robot address to set. The dashboard shows **robot: connected** when it has. If it says **not connected**, check that the robot is powered, on the same Wi-Fi, and that the tokens match.
5. The TTP223 pad is wired: VCC to 3V3, GND to GND, and SIG to GPIO 4.

Open the dashboard:

- Personality: [http://127.0.0.1:8787/dashboards/default](http://127.0.0.1:8787/dashboards/default)
- Heard text: [http://127.0.0.1:8787/dashboards/default/logs/heard](http://127.0.0.1:8787/dashboards/default/logs/heard)
- Instructions sent to OpenAI: [http://127.0.0.1:8787/dashboards/default/logs/instructions](http://127.0.0.1:8787/dashboards/default/logs/instructions)

The left side navigation has **Personality** and a **Logs** section. **Heard text** no longer records a sidecar transcript. Use **OpenAI instructions** to see the personality rules sent for that turn. Instruction logs are saved in MongoDB and stay available after a server restart.

## How to talk to EVE

1. Touch the pad on the robot.
2. The face switches to listen.
3. Speak toward the robot.
4. Stop talking. EVE replies through the robot speaker in the same language you used.
5. The socket closes. Touch the pad again for the next turn.

If you touch the pad and stay silent for about 8 seconds, the turn is skipped. Touch the pad and speak again.

## Set a trait to an exact value

“Set to value” means: choose one personality trait and give it a number from 0 to 100.

### By voice

Touch the pad, then say a clear sentence such as:

- “Set energy to 60.”
- “Set humor to 20 percent.”
- “Make warmth 80.”
- “Set rudeness sensitivity to 50.”

EVE hears the request, saves the new number, and should confirm the saved value out loud.

You can also ask:

- “What is your personality?”
- “Reset your personality.”
- “Raise humor by 10.”
- “Lower energy by 15.”

Raising or lowering is a change from the current number. Setting to a value replaces the current number.

### On the dashboard

On the personality page, each trait has:

- a slider
- a number box from 0 to 100

Move the slider or type the number. The dashboard saves shortly after you stop editing. You can also press **Save now**.

A successful save shows that voice will use the new values. If saving fails, the page says the traits were not stored, and the old values stay in place.

**Reset starter EVE** returns every trait to the starter numbers.

## What happens after you say “set energy to 60”

1. The touch pad opens one live voice turn.
2. The robot mic streams your speech to OpenAI.
3. OpenAI recognizes the request and asks the server to set energy to 60.
4. The server checks the trait name and the number.
5. The number is rounded and kept between 0 and 100.
6. The new personality is saved in MongoDB.
7. The dashboard updates live.
8. EVE’s speaking rules are rebuilt from the new numbers.
9. Those updated rules are sent back for the rest of the same turn.
10. EVE speaks the confirmation, for example that energy is now 60.
11. Later replies follow the new energy level.

The instructions page shows the exact personality text that was sent. After a successful change in a live turn, a newer entry can appear with the updated numbers.

## Traits you can set

| Trait | What a low number does | What a high number does |
| --- | --- | --- |
| Humor | Almost no jokes | Playful, still short |
| Directness | Softer, gentler | Blunt and exact |
| Warmth | Cool and reserved | Warm and openly kind |
| Formality | Casual spoken language | Very formal and exact |
| Energy | Calm and low-energy | High energy, still controlled |
| Patience | Cuts rambling short | Very patient, never rushes |
| Curiosity | Answers only | Asks one short question when useful |
| Rudeness sensitivity | Ignores tone unless it blocks the task | Stops the turn if you are rude |

Numbers are percents:

- 0 is the weakest setting
- 50 is a middle setting
- 100 is the strongest setting

EVE does not treat every number as a unique personality. Nearby numbers share a speaking style. Example for energy:

- 0–30: calm and low-energy
- 31–60: steady energy
- 61–85: upbeat
- 86–100: high energy, still controlled

So “set energy to 60” saves **60** and uses the steady-energy style. “Set energy to 61” saves **61** and uses the upbeat style.

## Starter values

If you reset personality, EVE returns to:

| Trait | Starter value |
| --- | --- |
| Humor | 70 |
| Directness | 85 |
| Warmth | 40 |
| Formality | 55 |
| Energy | 50 |
| Patience | 45 |
| Curiosity | 60 |
| Rudeness sensitivity | 80 |

Your live values can differ from these if you already saved changes. Those live values are stored in MongoDB and survive a server restart.

## Names EVE understands

You can say the trait name, and a few everyday aliases:

- humor, funny, jokes
- directness, strict, strictness
- warmth, warm
- formality, formal
- energy
- patience
- curiosity
- rudeness, rudeness sensitivity

If the trait name is unknown, the change is rejected and the old values stay.

## How to check that a set-to-value request worked

1. Watch the dashboard. The trait slider and number should show the new value.
2. Listen for EVE to say the saved number.
3. Heard-text logging is off. The sidecar transcript is no longer saved.
4. Open **Logs → OpenAI instructions** and confirm the trait line, for example `Energy is 60/100`.
5. Optionally open MongoDB Compass: database `eve`. Collection `eves` holds personality. Collection `heard_logs` holds heard text. Collection `instruction_logs` holds OpenAI instructions.

If the dashboard did not change, the request was not saved. Touch the pad and try a slower, clearer sentence: trait name, then the number.

## Mac actions

Eve can do a desk action on the Mac when you ask. After you touch the pad, say the request in ordinary words, such as “Open the calendar.” Eve says she can do it and will do it, then the Mac helper runs the matching command. She confirms only after the Mac reports success. The helper accepts only the exact commands below. The command name is uppercase. Anything after the name is the parameter.

The starting commands below are in the helper now. The later commands are listed so the full Mac vocabulary is visible. Those later actions are documented and are not in the helper yet.

For calendar events, Eve asks for the day or time when it is not clear. If you do not say how early to remind you, she uses a 30-minute alert.

| Say this command | What the Mac does |
| --- | --- |
| `OPEN_CALENDAR` | Opens Calendar |
| `OPEN_NOTES` | Opens Notes |
| `OPEN_APP <name>` | Opens the named app, for example `OPEN_APP Safari` |
| `SET_REMINDER <text>` | Creates a reminder, for example `SET_REMINDER Buy tea` |
| `SET_CALENDAR_EVENT <title> \| <start> \| <end> \| <alert_minutes>` | Creates a Calendar event with an alert, for example `SET_CALENDAR_EVENT Lunch with Sam \| 2026-12-16T12:00:00 \| 2026-12-16T13:00:00 \| 30` |
| `DELETE_CALENDAR_EVENT <title> \| <start>` | Deletes a matching Calendar event, for example `DELETE_CALENDAR_EVENT Lunch with Sam \| 2026-12-16T12:00:00` |
| `OPEN_URL <url>` | Opens that web address in the browser |
| `OPEN_PATH <path>` | Opens a file or folder at that path |
| `SEARCH_WEB <query>` | Opens a web search for those words |
| `SEND_MESSAGE <recipient> \| <text>` | Sends that message to the recipient |
| `SET_VOLUME <level>` | Sets volume from 0 to 100 |
| `SET_DARKMODE <state>` | Sets dark mode to `on` or `off` |
| `TOGGLE_DARKMODE` | Switches dark mode |
| `TAKE_SCREENSHOT` | Saves a screenshot |
| `LOCK_SCREEN` | Locks the Mac |
| `PLAY_MEDIA` | Plays or resumes media |
| `PAUSE_MEDIA` | Pauses media |
| `GET_TIME` | Returns the current time |
| `GET_WEATHER` | Returns the current weather |
| `OPEN_SITE <name>` | Opens a known site: `calendar`, `mail`, `maps`, `news`, or `weather` |

A successful command comes back as a short success. A bad command, a missing parameter, or a failed Mac action comes back as a short error. The full syntax is also in `executor/commands.md`.

## Common problems

**EVE did not hear you.** Speak toward the robot. Wait until the face shows listen before talking.

**EVE asked you to repeat.** The audio was unclear. Touch the pad and say the trait and number again.

**EVE answered, but the number did not change.** The save failed, or the trait name was not recognized. Check the dashboard message and try a known trait name.

**The new style is not obvious on the next sentence.** Some neighboring values share a style. A change from 58 to 60 can keep the same energy style. Check the saved number on the dashboard.

**You changed a slider during a live turn.** The live turn picks up the new speaking rules. The next spoken reply uses them.
