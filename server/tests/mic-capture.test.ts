import { describe, expect, it } from "vitest";

import { MacMic } from "../src/mic.js";

describe("Mac mic live sample count", () => {
  it("keeps captured 24 kHz samples within a few percent of realtime", async () => {
    const mic = new MacMic("0");
    const chunks: Buffer[] = [];
    let firstAt = 0;

    mic.start((chunk) => {
      if (!firstAt) firstAt = Date.now();
      chunks.push(chunk);
    });

    await new Promise((resolve) => setTimeout(resolve, 3200));
    const stoppedAt = Date.now();
    mic.stop();
    await new Promise((resolve) => setTimeout(resolve, 150));

    expect(firstAt).toBeGreaterThan(0);
    const samples = chunks.reduce((sum, chunk) => sum + chunk.length, 0) / 2;
    const elapsedSec = (stoppedAt - firstAt) / 1000;
    const expected = elapsedSec * 24_000;
    const ratio = samples / expected;

    expect(elapsedSec).toBeGreaterThan(2.5);
    expect(ratio).toBeGreaterThanOrEqual(0.92);
    expect(ratio).toBeLessThanOrEqual(1.08);
  }, 20_000);
});
