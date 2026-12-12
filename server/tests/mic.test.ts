import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { macMicHelperPaths } from "../src/mic.js";

describe("Mac mic capture command", () => {
  it("captures with the native helper instead of FFmpeg avfoundation", () => {
    const paths = macMicHelperPaths();
    const source = readFileSync(paths.source, "utf8");
    expect(paths.source.endsWith("native/mac-mic.swift")).toBe(true);
    expect(source).toContain("AVAudioEngine");
    expect(source).not.toContain("ffmpeg");
    expect(source).not.toContain("avfoundation");
  });
});
