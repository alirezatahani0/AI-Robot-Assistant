import { readFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "src");

describe("Realtime voice path", () => {
  it("does not configure the gpt-4o-mini-transcribe sidecar", async () => {
    const realtime = await readFile(join(ROOT, "realtime.ts"), "utf8");
    const voice = await readFile(join(ROOT, "voice.ts"), "utf8");
    const config = await readFile(join(ROOT, "config.ts"), "utf8");
    expect(realtime).not.toContain("gpt-4o-mini-transcribe");
    expect(realtime).not.toContain("input_audio_transcription");
    expect(realtime).not.toContain("transcription:");
    expect(voice).not.toContain("onHeardText");
    expect(voice).not.toContain("transcribeLanguage");
    expect(config).not.toContain("transcribeLanguage");
    expect(config).not.toContain("EVE_TRANSCRIBE_LANGUAGE");
  });
});
