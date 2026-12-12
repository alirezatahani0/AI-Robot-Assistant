import { describe, expect, it } from "vitest";

import { resampleF32leToS16le } from "../src/mic-resample.js";

function sineF32le(sampleRate: number, seconds: number, hz = 440): Buffer {
  const samples = Math.round(sampleRate * seconds);
  const out = Buffer.alloc(samples * 4);
  for (let i = 0; i < samples; i += 1) {
    out.writeFloatLE(Math.sin((2 * Math.PI * hz * i) / sampleRate) * 0.4, i * 4);
  }
  return out;
}

describe("mic resample sample count", () => {
  it("keeps 24 kHz output within a few percent of the 24000/44100 ratio", () => {
    const seconds = 1;
    const input = sineF32le(44_100, seconds);
    const output = resampleF32leToS16le(input, 44_100, 24_000);
    const outputSamples = output.length / 2;
    const expected = seconds * 24_000;
    const ratio = outputSamples / expected;

    expect(input.length / 4).toBe(44_100);
    expect(ratio).toBeGreaterThanOrEqual(0.97);
    expect(ratio).toBeLessThanOrEqual(1.03);
  });
});
