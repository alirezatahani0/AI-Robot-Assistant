import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { CATEGORIES, LANGS, PHRASES, allPhrases, languageOf } from "../src/phrases/catalog.js";
import { generatePhrases } from "../src/phrases/generate.js";
import { PhraseLibrary, type Phrase } from "../src/phrases/library.js";
import { PhraseSpeaker, errorCategory } from "../src/phrases/speaker.js";
import { PHRASE_RATE, pcmToWav, wavToPcm } from "../src/phrases/wav.js";

const REAL_DIR = join(import.meta.dirname, "..", "assets", "phrases");
const pcm = (n = 2400) => Buffer.alloc(n * 2, 1);
const phrase = (category: string, lang: string, id: string): Phrase =>
  ({ id, category, lang, text: id, pcm: pcm(10) }) as unknown as Phrase;

describe("catalog", () => {
  it("has English and Farsi lines in every category", () => {
    for (const category of CATEGORIES) {
      for (const lang of LANGS) expect(PHRASES[category][lang].length).toBeGreaterThan(0);
    }
  });

  it("has unique ids and no repeated text within a language", () => {
    const all = allPhrases();
    expect(new Set(all.map((p) => `${p.id}:${p.lang}`)).size).toBe(all.length);
    for (const lang of LANGS) {
      const texts = all.filter((p) => p.lang === lang).map((p) => p.text);
      expect(new Set(texts).size).toBe(texts.length);
    }
  });

  it("keeps every line short enough to be a quick clip", () => {
    for (const p of allPhrases()) expect(p.text.length).toBeLessThan(80);
  });

  it("has several filler lines so they do not feel repeated", () => {
    expect(PHRASES.thinking.en.length).toBeGreaterThanOrEqual(5);
    expect(PHRASES.thinking.fa.length).toBeGreaterThanOrEqual(5);
  });

  it("tells Farsi from English", () => {
    expect(languageOf("سلام، چطوری؟")).toBe("fa");
    expect(languageOf("Hello there")).toBe("en");
    expect(languageOf("")).toBe("en");
    expect(languageOf(null)).toBe("en");
  });
});

describe("wav", () => {
  it("round-trips PCM and keeps the rate", () => {
    const data = pcm(500);
    const back = wavToPcm(pcmToWav(data))!;
    expect(back.rate).toBe(PHRASE_RATE);
    expect(back.pcm.equals(data)).toBe(true);
  });

  it("rejects junk, stereo, and 8 bit files", () => {
    expect(wavToPcm(Buffer.from("not a wav file at all, not even close, nope nope nope"))).toBeNull();
    const stereo = pcmToWav(pcm());
    stereo.writeUInt16LE(2, 22);
    expect(wavToPcm(stereo)).toBeNull();
    const eight = pcmToWav(pcm());
    eight.writeUInt16LE(8, 34);
    expect(wavToPcm(eight)).toBeNull();
  });
});

describe("generatePhrases", () => {
  const synth = async (text: string) => Buffer.alloc(4000 + text.length * 2, 3);

  it("makes every clip and a manifest, then keeps them on the next run", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-phr-"));
    const first = await generatePhrases({ dir, synth });
    expect(first.made).toBe(allPhrases().length);
    expect(first.failed).toEqual([]);
    const manifest = JSON.parse(await readFile(join(dir, "manifest.json"), "utf8"));
    expect(manifest.phrases).toHaveLength(allPhrases().length);
    const calls: string[] = [];
    const second = await generatePhrases({ dir, synth: async (t) => (calls.push(t), synth(t)) });
    expect(second).toMatchObject({ made: 0, kept: allPhrases().length });
    expect(calls).toEqual([]);
    await rm(dir, { recursive: true });
  });

  it("redoes a clip whose file was deleted, and one category when forced", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-phr-"));
    await generatePhrases({ dir, synth });
    await rm(join(dir, "en", "welcome_1.wav"));
    expect((await generatePhrases({ dir, synth })).made).toBe(1);
    const forced = await generatePhrases({ dir, synth, force: true, only: "ack" });
    expect(forced.made).toBe(PHRASES.ack.en.length + PHRASES.ack.fa.length);
    expect(forced.kept).toBe(allPhrases().length - forced.made);
  });

  it("reports a failure and still writes the others", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-phr-"));
    const result = await generatePhrases({
      dir,
      synth: async (text) => {
        if (text === PHRASES.sleep.en[0]) throw new Error("boom");
        return synth(text);
      },
    });
    expect(result.failed).toEqual(["sleep_1:en"]);
    expect(result.made).toBe(allPhrases().length - 1);
  });

  it("treats a tiny audio answer as a failure", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-phr-"));
    const result = await generatePhrases({ dir, synth: async () => Buffer.alloc(10), only: "ack" });
    expect(result.made).toBe(0);
    expect(result.failed.length).toBe(PHRASES.ack.en.length + PHRASES.ack.fa.length);
  });
});

describe("PhraseLibrary", () => {
  it("never picks the same line twice in a row when there is a choice", () => {
    const lib = new PhraseLibrary([phrase("thinking", "en", "a"), phrase("thinking", "en", "b"), phrase("thinking", "en", "c")]);
    let last = "";
    for (let i = 0; i < 60; i += 1) {
      const id = lib.pick("thinking", "en")!.id;
      expect(id).not.toBe(last);
      last = id;
    }
  });

  it("uses the only line when there is one, and falls back to English", () => {
    const lib = new PhraseLibrary([phrase("welcome", "en", "w1")]);
    expect(lib.pick("welcome", "en")!.id).toBe("w1");
    expect(lib.pick("welcome", "en")!.id).toBe("w1");
    expect(lib.pick("welcome", "fa")!.id).toBe("w1");
    expect(lib.pick("sleep", "en")).toBeNull();
    expect(lib.has("welcome", "fa")).toBe(true);
    expect(lib.has("sleep")).toBe(false);
  });

  it("picks the language from a text sample", () => {
    const lib = new PhraseLibrary([phrase("ack", "en", "e"), phrase("ack", "fa", "f")]);
    expect(lib.pickFor("ack", "سلام")!.id).toBe("f");
    expect(lib.pickFor("ack", "hello")!.id).toBe("e");
    expect(lib.pickFor("ack", null)!.id).toBe("e");
  });

  it("loads nothing from a folder with no manifest, and skips bad or unsafe entries", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-phr-"));
    expect((await PhraseLibrary.load(dir)).size()).toBe(0);
    await generatePhrases({ dir, synth: async () => pcm(2000), only: "ack" });
    await writeFile(join(dir, "en", "ack_1.wav"), "broken");
    const manifest = JSON.parse(await readFile(join(dir, "manifest.json"), "utf8"));
    manifest.phrases.push({ id: "ack_2", category: "ack", lang: "en", text: "x", file: "../../etc/passwd" });
    manifest.phrases.push({ id: "nope_1", category: "ack", lang: "en", text: "x", file: "en/ack_2.wav" });
    await writeFile(join(dir, "manifest.json"), JSON.stringify(manifest));
    const lib = await PhraseLibrary.load(dir);
    expect(lib.size()).toBe(PHRASES.ack.en.length + PHRASES.ack.fa.length - 1);
  });
});

describe("the shipped clips", () => {
  it("cover every phrase and are the right format and length", async () => {
    const lib = await PhraseLibrary.load(REAL_DIR);
    expect(lib.size()).toBe(allPhrases().length);
    for (const category of CATEGORIES) {
      for (const lang of LANGS) {
        for (let i = 0; i < 20; i += 1) {
          const clip = lib.pick(category, lang)!;
          const seconds = clip.pcm.length / 2 / PHRASE_RATE;
          expect(seconds, `${clip.id} ${clip.lang}`).toBeGreaterThan(0.3);
          expect(seconds, `${clip.id} ${clip.lang}`).toBeLessThan(8);
        }
      }
    }
  });

  it("keeps fillers short so they do not delay the answer", async () => {
    const lib = await PhraseLibrary.load(REAL_DIR);
    for (const lang of LANGS) {
      for (let i = 0; i < 40; i += 1) {
        const clip = lib.pick("thinking", lang)!;
        expect(clip.pcm.length / 2 / PHRASE_RATE, clip.id).toBeLessThan(3);
      }
    }
  });
});

describe("errorCategory", () => {
  it("chooses a line that fits the failure", () => {
    expect(errorCategory("No speech detected before timeout — touch the pad and speak.")).toBe("didnt_hear");
    expect(errorCategory("getaddrinfo ENOTFOUND api.openai.com")).toBe("error_no_internet");
    expect(errorCategory("TypeError: fetch failed")).toBe("error_no_internet");
    expect(errorCategory("Realtime response status=failed")).toBe("error_api");
    expect(errorCategory("429 Rate limit")).toBe("error_api");
    expect(errorCategory("Timed out waiting for Realtime response")).toBe("error_api");
    expect(errorCategory("something odd")).toBe("error_generic");
    expect(errorCategory("")).toBe("error_generic");
  });
});

describe("PhraseSpeaker", () => {
  const library = new PhraseLibrary([phrase("thinking", "en", "t")]);

  it("plays a clip when the robot is connected", async () => {
    const played: Buffer[] = [];
    const speaker = new PhraseSpeaker(library, { connected: () => true, playPcm24: async (b) => void played.push(b) });
    await speaker.say("thinking");
    expect(played).toHaveLength(1);
  });

  it("does nothing when the robot is offline or there is no clip", async () => {
    const played: Buffer[] = [];
    const robot = { connected: () => false, playPcm24: async (b: Buffer) => void played.push(b) };
    expect(new PhraseSpeaker(library, robot).begin("thinking")).toBeNull();
    robot.connected = () => true;
    expect(new PhraseSpeaker(library, robot).begin("sleep")).toBeNull();
    expect(played).toHaveLength(0);
  });

  it("swallows a playback failure", async () => {
    const logs: string[] = [];
    const speaker = new PhraseSpeaker(
      library,
      { connected: () => true, playPcm24: async () => { throw new Error("link down"); } },
      (line) => logs.push(line),
    );
    await expect(speaker.say("thinking")).resolves.toBeUndefined();
    expect(logs[0]).toContain("link down");
  });
});
