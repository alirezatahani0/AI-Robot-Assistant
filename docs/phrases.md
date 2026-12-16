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
| `wifi_connected`, `wifi_lost`, `server_lost`, `sleep`, `busy`, `ack`, `mac_offline` | Ready to use. Not played yet. Needed for on-robot playback (see below) | "Wi-Fi connected." |

Every line has English and Farsi versions. The language follows Eve's last reply: Arabic script means Farsi, anything else English. One line is picked at random and never the same one twice in a row.

## Change or add phrases

1. Edit `server/src/phrases/catalog.ts`.
2. Run `cd server && npm run phrases`. It makes only the missing or changed clips.
3. Other options: `npm run phrases -- --force` redoes everything, `npm run phrases -- --only thinking` one category. The voice comes from `ROBOT_PHRASE_VOICE` (default: the Realtime voice). It costs a few cents for the full set.
4. Restart the server.

Set `ROBOT_FILLERS=0` in `.env` to turn off the "hmm" filler but keep the other phrases.

## Playing without the server (on the robot)

Not built yet. The clips are standard WAV files: 24 kHz, mono, 16-bit. To play them from the robot's flash when Wi-Fi or the server is down, the firmware needs a storage partition and a small player. That is firmware work. `wifi_connected`, `wifi_lost` and `server_lost` are written for that case, since the server cannot say them when it cannot be reached.
