// Usage: npm run robot-phrases [-- --gain 0.9]
// Copies the lines the robot must say by itself (when Wi-Fi or the server is down) into the robot's flash image.
// Files go to firmware/bringup/data/phrases as raw 16 kHz mono 8-bit mu-law (half the size of PCM; the robot's flash is small). Then flash them with
// `pio run -e esp32dev -t uploadfs` from firmware/bringup. Needs ffmpeg.
import { spawn } from "node:child_process";
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { LANGS, allPhrases, type Category } from "../src/phrases/catalog.js";
import { wavToPcm } from "../src/phrases/wav.js";

/** Which lines live on the robot. The shortest line of each category and language is used, to keep the flash small. */
export const ROBOT_CATEGORIES: Category[] = ["wifi_connected", "wifi_lost", "server_lost"];
const ROBOT_RATE = 16000;
const BUDGET_KB = 360;

const here = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const gainArg = args.includes("--gain") ? Number(args[args.indexOf("--gain") + 1]) : Number(process.env.ROBOT_ESP_GAIN || 0.9);
const gain = Number.isFinite(gainArg) && gainArg > 0 ? gainArg : 0.9;
const from = join(here, "..", "assets", "phrases");
const to = join(here, "..", "..", "firmware", "bringup", "data", "phrases");

function convert(pcm: Buffer, rate: number): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const ff = spawn("ffmpeg", ["-v", "error", "-f", "s16le", "-ar", String(rate), "-ac", "1", "-i", "pipe:0", "-af", `volume=${gain}`, "-f", "mulaw", "-ar", String(ROBOT_RATE), "-ac", "1", "pipe:1"]);
    const out: Buffer[] = [];
    ff.stdout.on("data", (chunk: Buffer) => out.push(chunk));
    ff.on("error", reject);
    ff.on("close", (code) => (code === 0 ? resolve(Buffer.concat(out)) : reject(new Error(`ffmpeg exited with ${code}`))));
    ff.stdin.on("error", () => undefined);
    ff.stdin.end(pcm);
  });
}

await rm(to, { recursive: true, force: true });
await mkdir(to, { recursive: true });
let total = 0;
for (const category of ROBOT_CATEGORIES) {
  for (const lang of LANGS) {
    let best: { pcm: Buffer; rate: number; id: string } | null = null;
    for (const spec of allPhrases().filter((item) => item.category === category && item.lang === lang)) {
      const wav = wavToPcm(await readFile(join(from, lang, `${spec.id}.wav`)));
      if (!wav) throw new Error(`${lang}/${spec.id}.wav is not a mono 16-bit WAV. Run npm run phrases first.`);
      if (!best || wav.pcm.length < best.pcm.length) best = { ...wav, id: spec.id };
    }
    if (!best) throw new Error(`no ${lang} line for ${category}`);
    const pcm = await convert(best.pcm, best.rate);
    await writeFile(join(to, `${category}_${lang}.ul`), pcm);
    total += pcm.length;
    console.log(`${category}_${lang}.ul  ${(pcm.length / ROBOT_RATE).toFixed(1)} s  ${Math.round(pcm.length / 1024)} KB`);
  }
}
console.log(`Total ${Math.round(total / 1024)} KB in ${to}`);
if (total > BUDGET_KB * 1024) {
  console.error(`Too big: the robot's flash has room for about ${BUDGET_KB} KB of phrases next to the face images. Use shorter lines.`);
  process.exit(1);
}
