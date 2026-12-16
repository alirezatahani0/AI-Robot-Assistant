import { config as loadEnv } from "dotenv";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = dirname(fileURLToPath(import.meta.url));

loadEnv({ path: join(ROOT, "..", "..", ".env") });
loadEnv({ path: join(ROOT, "..", ".env") });

function executorFileToken(): string {
  try {
    const raw = readFileSync(join(ROOT, "..", "..", "executor", "config.json"), "utf8");
    const parsed = JSON.parse(raw) as { token?: string };
    return (parsed.token || "").trim();
  } catch {
    return "";
  }
}

export const config = {
  port: Number(process.env.PORT || process.env.EVE_PORT || 8787),
  host: process.env.EVE_BIND || "0.0.0.0",
  publicUrl: process.env.PUBLIC_URL || "",
  openaiKey: (process.env.OPENAI_API_KEY || "").trim(),
  model: process.env.ROBOT_REALTIME_MODEL || "gpt-realtime-2.1-mini",
  voice: process.env.ROBOT_REALTIME_VOICE || "marin",
  dataDir: process.env.EVE_DATA_DIR || join(ROOT, "..", "data"),
  mongoUri: (process.env.MONGODB_URI || "mongodb://127.0.0.1:27017").trim(),
  personalityPath:
    process.env.EVE_PERSONALITY_PATH || join(ROOT, "..", "data", "eves", "default.json"),
  robotToken: (process.env.ROBOT_TOKEN || "").trim(),
  robotDiscoveryPort: Number(process.env.ROBOT_DISCOVERY_PORT || 8791),
  phrasesDir: process.env.EVE_PHRASES_DIR || join(ROOT, "..", "assets", "phrases"),
  fillers: process.env.ROBOT_FILLERS !== "0",
  /** Minutes without a touch before Eve says she is going to sleep. 0 turns it off. */
  sleepAfterMin: Number(process.env.ROBOT_SLEEP_AFTER_MIN ?? 10) || 0,
  espGain: Number(process.env.ROBOT_ESP_GAIN || 0.9),
  priceInPerMillion: Number(process.env.ROBOT_PRICE_IN_PER_MILLION || 0),
  priceOutPerMillion: Number(process.env.ROBOT_PRICE_OUT_PER_MILLION || 0),
  micDevice: process.env.EVE_MIC_DEVICE || "0",
  voiceLoop: process.env.EVE_VOICE_LOOP !== "0",
  silenceMs: Number(process.env.ROBOT_REALTIME_SILENCE_MS || 600),
  maxTurnSec: Number(process.env.ROBOT_REALTIME_MAX_TURN_SEC || 20),
  noSpeechSec: Number(process.env.ROBOT_REALTIME_NO_SPEECH_SEC || 8),
  executorToken: (process.env.EVE_EXECUTOR_TOKEN || executorFileToken()).trim(),
  sessionToken: (process.env.EVE_SESSION_TOKEN || "").trim(),
};
