// Usage: npm run phrases [-- --force] [-- --only thinking] [-- --lang fa]
import { config as loadEnv } from "dotenv";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import OpenAI from "openai";

import { generatePhrases } from "../src/phrases/generate.js";

const here = dirname(fileURLToPath(import.meta.url));
loadEnv({ path: join(here, "..", ".env"), quiet: true });
loadEnv({ path: join(here, "..", "..", ".env"), quiet: true });

const key = (process.env.OPENAI_API_KEY || "").trim();
if (!key) {
  console.error("OPENAI_API_KEY is not set.");
  process.exit(1);
}
const args = process.argv.slice(2);
const only = args.includes("--only") ? args[args.indexOf("--only") + 1] : undefined;
const lang = args.includes("--lang") ? (args[args.indexOf("--lang") + 1] as "en" | "fa") : undefined;
const voice = process.env.ROBOT_PHRASE_VOICE || process.env.ROBOT_REALTIME_VOICE || "marin";
const client = new OpenAI({ apiKey: key });

const STYLE: Record<string, string> = {
  en: "Voice of Eve, a warm, quick, playful desk robot. Natural and short. Do not add any words.",
  fa:
    "Voice of Eve, a warm, quick, playful desk robot. Speak as a native Persian (Farsi) speaker born and raised in Tehran, " +
    "in casual spoken Tehrani Persian (لهجه تهرانی). Use authentic Persian phonetics: " +
    "a tapped/trilled 'r', the uvular 'gh/q' sound (ق، غ), the 'kh' sound (خ), a glottal stop for ع and ئ, " +
    "crisp Persian vowels, and natural Persian rhythm, stress and intonation. " +
    "Absolutely no English or American accent, no foreign accent, no English-style 'r' or vowels. " +
    "Sound like a young woman chatting naturally in Tehran. Short and natural. Do not add any words.",
};

const result = await generatePhrases({
  dir: join(here, "..", "assets", "phrases"),
  force: args.includes("--force"),
  only,
  lang,
  log: console.log,
  synth: async (text, lang) => {
    const response = await client.audio.speech.create({
      model: process.env.ROBOT_PHRASE_MODEL || "gpt-4o-mini-tts",
      voice: voice as never,
      input: text,
      instructions: STYLE[lang],
      response_format: "pcm",
    });
    return Buffer.from(await response.arrayBuffer());
  },
});
console.log(`Done: ${result.made} made, ${result.kept} kept, ${result.failed.length} failed.`);
process.exit(result.failed.length ? 1 : 0);
