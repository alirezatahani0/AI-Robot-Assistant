import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { compileInstructions } from "../src/personality/compile.js";
import { DEFAULT_PERSONALITY } from "../src/personality/defaults.js";
import { PersonalityStore } from "../src/personality/store.js";
import { applyPersonalityTool } from "../src/personality/tools.js";

describe("personality store", () => {
  it("loads the starter EVE profile when no file exists", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-"));
    const store = new PersonalityStore(join(dir, "eve.json"));
    const profile = await store.load();
    expect(profile.name).toBe("EVE");
    expect(profile.traits.humor).toBe(70);
    expect(profile.traits.directness).toBe(85);
    expect(profile.traits.rudenessSensitivity).toBe(80);
  });

  it("clamps trait edits to 0-100 and persists them", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-"));
    const path = join(dir, "eve.json");
    const store = new PersonalityStore(path);
    await store.load();
    const updated = await store.updateTraits({ humor: 140, warmth: -4 });
    expect(updated.traits.humor).toBe(100);
    expect(updated.traits.warmth).toBe(0);
    const saved = JSON.parse(await readFile(path, "utf8"));
    expect(saved.traits.humor).toBe(100);
    expect(saved.traits.warmth).toBe(0);
  });
});

describe("instruction compiler", () => {
  it("turns humor 80 into frequent short jokes", () => {
    const text = compileInstructions({
      ...DEFAULT_PERSONALITY,
      traits: { ...DEFAULT_PERSONALITY.traits, humor: 80 },
    });
    expect(text).toContain("You are EVE");
    expect(text).toContain("Humor is 80/100");
    expect(text).toMatch(/joke in most replies/i);
  });

  it("turns humor 10 into almost no jokes", () => {
    const text = compileInstructions({
      ...DEFAULT_PERSONALITY,
      traits: { ...DEFAULT_PERSONALITY.traits, humor: 10 },
    });
    expect(text).toContain("Humor is 10/100");
    expect(text).toMatch(/almost no jokes/i);
    expect(text).not.toMatch(/joke in most replies/i);
  });
});

describe("personality tools", () => {
  it("applies a voice set_trait command and returns the saved value", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-"));
    const store = new PersonalityStore(join(dir, "eve.json"));
    await store.load();
    const result = await applyPersonalityTool(store, "set_trait", {
      trait: "humor",
      value: 80,
    });
    expect(result.ok).toBe(true);
    expect(result.profile.traits.humor).toBe(80);
    expect(store.current().traits.humor).toBe(80);
  });

  it("sets energy to 60 from a spoken set_trait command", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-"));
    const store = new PersonalityStore(join(dir, "eve.json"));
    await store.load();
    const result = await applyPersonalityTool(store, "set_trait", {
      trait: "energy",
      value: 60,
    });
    expect(result.ok).toBe(true);
    expect(result.profile.traits.energy).toBe(60);
    expect(store.current().traits.energy).toBe(60);
  });

  it("rejects an unknown trait", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-"));
    const store = new PersonalityStore(join(dir, "eve.json"));
    await store.load();
    const result = await applyPersonalityTool(store, "set_trait", {
      trait: "sparkle",
      value: 50,
    });
    expect(result.ok).toBe(false);
    expect(store.current().traits.humor).toBe(70);
  });
});
