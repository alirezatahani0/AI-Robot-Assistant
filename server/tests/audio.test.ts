import { describe, expect, it } from "vitest";

import { playHeader, resamplePcm16 } from "../src/audio.js";

describe("audio helpers", () => {
  it("resamples 24 kHz PCM down to 16 kHz", () => {
    const src = Buffer.alloc(24_000 * 2);
    const out = resamplePcm16(src, 24_000, 16_000);
    expect(out.length).toBe(16_000 * 2);
  });

  it("builds the ESP PLAY header", () => {
    const header = playHeader(3200);
    expect(header.subarray(0, 4).toString("ascii")).toBe("PLAY");
    expect(header.readUInt32LE(4)).toBe(3200);
  });
});
