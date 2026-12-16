# Stored phrases

Short voice clips made once with OpenAI text to speech and saved in `server/assets/phrases/`. Eve plays them without waiting for the model, so they work between API calls and when the API is down.

## What exists

| Category | When it plays | Example |
| --- | --- | --- |
| `welcome` | The robot connects for the first time after the server starts | "Hi, I'm Eve. Ready when you are." |
| `connected` | The robot reconnects later | "I'm back online." |
| `thinking` | The moment you stop speaking, while the model works. Plays on every turn | "Hmm...", "Let me see..." |
| `didnt_hear` | You touched the pad and said nothing | "I didn't catch that. Touch me and try again." |
| `error_api` | The Realtime service failed or timed out | "My thinking service isn't answering." |
| `error_no_internet` | A network error | "I can't reach the internet." |
| `error_generic` | Any other failure | "Oops, something went wrong." |
| `busy` | The model is still thinking after 7 seconds | "I'm still thinking, hold on." |
| `ack` | A Mac action (open an app, set a reminder, and so on) worked. Plays right away, before Eve's spoken answer | "Done." |
| `mac_offline` | Eve tried a Mac action but the Mac helper is not running | "I can't reach your Mac helper right now." |
| `sleep` | Nobody touched the robot for 10 minutes (`ROBOT_SLEEP_AFTER_MIN`, 0 turns it off). Plays once, again after the next turn | "Going to sleep." |
| `wifi_connected`, `wifi_lost`, `server_lost` | Played by the robot itself, from its own flash, because the server cannot talk to it then. See below | "Wi-Fi connected." |

Every line has English and Farsi versions. The language follows Eve's last reply: Arabic script means Farsi, anything else English. One line is picked at random and never the same one twice in a row.

## Change or add phrases

1. Edit `server/src/phrases/catalog.ts`.
2. Run `cd server && npm run phrases`. It makes only the missing or changed clips.
3. Other options: `npm run phrases -- --force` redoes everything, `npm run phrases -- --only thinking` one category. The voice comes from `ROBOT_PHRASE_VOICE` (default: the Realtime voice). It costs a few cents for the full set.
4. Restart the server.

Set `ROBOT_FILLERS=0` in `.env` to turn off the "hmm" filler but keep the other phrases.

## Playing without the server (on the robot)

`wifi_lost`, `server_lost` and `wifi_connected` are played by the robot, since the server cannot reach it when the Wi-Fi or the link is down.

- The robot keeps one short clip per line and language in its flash (SPIFFS, `/phrases/<name>_<lang>.ul`). They are 16 kHz mono 8-bit mu-law so they fit next to the face images.
- Make them with `cd server && npm run robot-phrases`. It picks the shortest line of each category, converts it, and refuses to go over the size budget. Then flash them with `cd firmware/bringup && pio run -e esp32dev -t uploadfs`.
- The server tells the robot the language Eve is speaking (`lang` message), so the clip matches the last reply. The default is English.
- The robot says "Wi-Fi lost" after 3 seconds without Wi-Fi, "server lost" after 3 seconds without the server (only if the Wi-Fi is still up), and "Wi-Fi connected" when the Wi-Fi comes back after it said it was lost. Startup stays quiet; the server greets once the link is up.
- Keep these lines short: the robot's flash is nearly full.
