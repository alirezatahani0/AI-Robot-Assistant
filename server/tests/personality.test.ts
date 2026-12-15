import { describe, expect, it } from "vitest";

import { compileInstructions } from "../src/personality/compile.js";
import { DEFAULT_PERSONALITY } from "../src/personality/defaults.js";
import { MemoryEveRepository } from "../src/personality/repository.js";
import { PersonalityStore } from "../src/personality/store.js";
import { applyPersonalityTool } from "../src/personality/tools.js";

describe("personality store", () => {
  it("loads the starter EVE profile when no document exists", async () => {
    const store = new PersonalityStore("default", new MemoryEveRepository());
    const profile = await store.load();
    expect(profile.name).toBe("EVE");
    expect(profile.traits.humor).toBe(70);
    expect(profile.traits.directness).toBe(85);
    expect(profile.traits.rudenessSensitivity).toBe(80);
  });

  it("clamps trait edits to 0-100 and persists them", async () => {
    const repo = new MemoryEveRepository();
    const store = new PersonalityStore("default", repo);
    await store.load();
    const updated = await store.updateTraits({ humor: 140, warmth: -4 });
    expect(updated.traits.humor).toBe(100);
    expect(updated.traits.warmth).toBe(0);
    const saved = await repo.load("default");
    expect(saved?.traits.humor).toBe(100);
    expect(saved?.traits.warmth).toBe(0);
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

  it("speaks as Eve, a warm playful young woman", () => {
    const text = compileInstructions(DEFAULT_PERSONALITY);
    expect(text).toContain("about 26");
    expect(text).toMatch(/innocent/i);
    expect(text).toMatch(/playful/i);
    expect(text).toMatch(/wholesome/i);
    expect(text).toMatch(/warm/i);
  });

  it("requires replies in the same language the user spoke", () => {
    const text = compileInstructions(DEFAULT_PERSONALITY);
    expect(text).toMatch(/same language the user just spoke/i);
    expect(text).toMatch(/Persian \(Farsi\)/i);
    expect(text).toMatch(/Do not switch to English unless they spoke English/i);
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
    const store = new PersonalityStore("default", new MemoryEveRepository());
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
    const store = new PersonalityStore("default", new MemoryEveRepository());
    await store.load();
    const result = await applyPersonalityTool(store, "set_trait", {
      trait: "energy",
      value: 60,
    });
    expect(result.ok).toBe(true);
    expect(result.profile.traits.energy).toBe(60);
    expect(store.current().traits.energy).toBe(60);
  });

  it("returns a failed tool result when personality persist throws", async () => {
    const repo = new MemoryEveRepository();
    const store = new PersonalityStore("default", repo);
    await store.load();
    repo.save = async () => {
      throw new Error("mongo write failed");
    };
    const result = await applyPersonalityTool(store, "set_trait", {
      trait: "energy",
      value: 60,
    });
    expect(result.ok).toBe(false);
    expect(result.error).toBe("personality save failed");
    expect(store.current().traits.energy).toBe(50);
  });

  it("rejects an unknown trait", async () => {
    const store = new PersonalityStore("default", new MemoryEveRepository());
    await store.load();
    const result = await applyPersonalityTool(store, "set_trait", {
      trait: "sparkle",
      value: 50,
    });
    expect(result.ok).toBe(false);
    expect(store.current().traits.humor).toBe(70);
  });
});
