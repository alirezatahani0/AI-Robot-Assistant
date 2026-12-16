import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

import { allPhrases, type PhraseSpec } from "./catalog.js";
import { MANIFEST_NAME, type Manifest } from "./library.js";
import { PHRASE_RATE, pcmToWav } from "./wav.js";

export type Synth = (text: string, lang: PhraseSpec["lang"]) => Promise<Buffer>;

export type GenerateResult = { made: number; kept: number; failed: string[] };

/** Makes the audio files that are missing or whose text changed. Safe to run again. */
export async function generatePhrases(options: {
  dir: string;
  synth: Synth;
  force?: boolean;
  only?: string;
  lang?: PhraseSpec["lang"];
  log?: (line: string) => void;
}): Promise<GenerateResult> {
  const log = options.log ?? (() => undefined);
  let previous: Manifest = { rate: PHRASE_RATE, phrases: [] };
  try {
    previous = JSON.parse(await readFile(join(options.dir, MANIFEST_NAME), "utf8")) as Manifest;
  } catch {
    // First run.
  }
  const old = new Map(previous.phrases.map((entry) => [`${entry.id}:${entry.lang}`, entry]));
  const result: GenerateResult = { made: 0, kept: 0, failed: [] };
  const entries: Manifest["phrases"] = [];

  for (const spec of allPhrases()) {
    const file = `${spec.lang}/${spec.id}.wav`;
    const before = old.get(`${spec.id}:${spec.lang}`);
    const wanted = (!options.only || spec.category === options.only) && (!options.lang || spec.lang === options.lang);
    let exists = false;
    if (before) {
      try {
        await readFile(join(options.dir, file));
        exists = true;
      } catch {
        exists = false;
      }
    }
    if (exists && before!.text === spec.text && (!options.force || !wanted)) {
      entries.push({ ...spec, file });
      result.kept += 1;
      continue;
    }
    if (!wanted) continue;
    try {
      const pcm = await options.synth(spec.text, spec.lang);
      if (pcm.length < 1000) throw new Error("audio was empty");
      await mkdir(join(options.dir, spec.lang), { recursive: true });
      await writeFile(join(options.dir, file), pcmToWav(pcm));
      entries.push({ ...spec, file });
      result.made += 1;
      log(`made ${file}  "${spec.text}"`);
    } catch (err) {
      result.failed.push(`${spec.id}:${spec.lang}`);
      log(`FAILED ${file}: ${String(err)}`);
    }
  }
  await mkdir(options.dir, { recursive: true });
  await writeFile(join(options.dir, MANIFEST_NAME), JSON.stringify({ rate: PHRASE_RATE, phrases: entries }, null, 2) + "\n");
  return result;
}
