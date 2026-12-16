import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { allPhrases, languageOf, type Category, type Lang, type PhraseSpec } from "./catalog.js";
import { PHRASE_RATE, wavToPcm } from "./wav.js";

export type Phrase = PhraseSpec & { pcm: Buffer };

export type Manifest = { rate: number; phrases: Array<PhraseSpec & { file: string }> };

export const MANIFEST_NAME = "manifest.json";

/** Pre-made voice clips. Picks one at random and avoids saying the same line twice in a row. */
export class PhraseLibrary {
  private readonly byCategory = new Map<string, Phrase[]>();
  private readonly last = new Map<string, string>();

  constructor(
    phrases: Phrase[],
    private readonly random: () => number = Math.random,
  ) {
    for (const phrase of phrases) {
      const key = `${phrase.category}:${phrase.lang}`;
      const list = this.byCategory.get(key) ?? [];
      list.push(phrase);
      this.byCategory.set(key, list);
    }
  }

  static async load(dir: string, random?: () => number): Promise<PhraseLibrary> {
    let manifest: Manifest;
    try {
      manifest = JSON.parse(await readFile(join(dir, MANIFEST_NAME), "utf8")) as Manifest;
    } catch {
      return new PhraseLibrary([], random);
    }
    const known = new Map(allPhrases().map((spec) => [spec.id + ":" + spec.lang, spec]));
    const phrases: Phrase[] = [];
    for (const entry of manifest.phrases ?? []) {
      const spec = known.get(entry.id + ":" + entry.lang);
      if (!spec || typeof entry.file !== "string" || entry.file.includes("..")) continue;
      try {
        const wav = wavToPcm(await readFile(join(dir, entry.file)));
        if (wav && wav.rate === PHRASE_RATE && wav.pcm.length > 0) phrases.push({ ...spec, pcm: wav.pcm });
      } catch {
        // A missing clip is fine. The rest still work.
      }
    }
    return new PhraseLibrary(phrases, random);
  }

  size(): number {
    let total = 0;
    for (const list of this.byCategory.values()) total += list.length;
    return total;
  }

  has(category: Category, lang: Lang = "en"): boolean {
    return (this.byCategory.get(`${category}:${lang}`) ?? this.byCategory.get(`${category}:en`) ?? []).length > 0;
  }

  /** A random clip for the category in that language, or English when there is none. */
  pick(category: Category, lang: Lang = "en"): Phrase | null {
    const list = this.byCategory.get(`${category}:${lang}`) ?? this.byCategory.get(`${category}:en`);
    if (!list?.length) return null;
    const key = `${category}:${list[0].lang}`;
    const previous = this.last.get(key);
    const choices = list.length > 1 ? list.filter((item) => item.id !== previous) : list;
    const chosen = choices[Math.min(choices.length - 1, Math.floor(this.random() * choices.length))];
    this.last.set(key, chosen.id);
    return chosen;
  }

  /** Same as pick, with the language taken from a piece of text such as the last reply. */
  pickFor(category: Category, sample: string | null | undefined): Phrase | null {
    return this.pick(category, languageOf(sample));
  }
}
