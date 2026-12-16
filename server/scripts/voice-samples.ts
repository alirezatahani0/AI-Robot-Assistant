// Usage: npm run voice-samples [-- --text "..."] [-- --voices marin,coral]
// Says one Farsi line in several female voices with the same prompt and processing as the real phrases.
// Files go to server/tmp/voice-samples so you can play them side by side. Nothing in assets/ is changed.
import { config as loadEnv } from "dotenv";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import OpenAI from "openai";

import { PHRASES } from "../src/phrases/catalog.js";
import { pcmToWav } from "../src/phrases/wav.js";
import { STYLE, TEMPO, tidy } from "./phrase-voice.js";

const here = dirname(fileURLToPath(import.meta.url));
loadEnv({ path: join(here, "..", ".env"), quiet: true });
loadEnv({ path: join(here, "..", "..", ".env"), quiet: true });

const key = (process.env.OPENAI_API_KEY || "").trim();
if (!key) {
  console.error("OPENAI_API_KEY is not set.");
  process.exit(1);
}
const args = process.argv.slice(2);
const arg = (name: string) => (args.includes(name) ? args[args.indexOf(name) + 1] : undefined);
const text = arg("--text") ?? PHRASES.welcome.fa[0];
const voices = (arg("--voices") ?? "marin,coral,nova,shimmer,sage,alloy").split(",");
const out = join(here, "..", "tmp", "voice-samples");
const client = new OpenAI({ apiKey: key });

await mkdir(out, { recursive: true });
console.log(`"${text}"`);
for (const voice of voices) {
  try {
    const response = await client.audio.speech.create({
      model: process.env.ROBOT_PHRASE_MODEL || "gpt-4o-mini-tts",
      voice: voice as never,
      input: text,
      instructions: STYLE.fa,
      response_format: "pcm",
    });
    const pcm = await tidy(Buffer.from(await response.arrayBuffer()), TEMPO.fa);
    const file = join(out, `${voice}.wav`);
    await writeFile(file, pcmToWav(pcm));
    console.log(`made ${file}`);
  } catch (err) {
    console.log(`FAILED ${voice}: ${String(err)}`);
  }
}
