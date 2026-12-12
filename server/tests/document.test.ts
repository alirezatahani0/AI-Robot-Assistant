import { describe, expect, it } from "vitest";

import { DEFAULT_PERSONALITY } from "../src/personality/defaults.js";
import { docFromProfile, profileFromDoc } from "../src/personality/document.js";

describe("EVE Mongo documents", () => {
  it("clamps traits when reading a document", () => {
    const profile = profileFromDoc({
      _id: "default",
      name: "EVE",
      pronouns: "she/her",
      traits: { ...DEFAULT_PERSONALITY.traits, humor: 140, warmth: -4 },
      updatedAt: "2026-12-12T22:38:31.870Z",
    });
    expect(profile.traits.humor).toBe(100);
    expect(profile.traits.warmth).toBe(0);
  });

  it("writes the EVE id as _id", () => {
    const doc = docFromProfile("default", DEFAULT_PERSONALITY);
    expect(doc._id).toBe("default");
    expect(doc.traits.directness).toBe(85);
  });
});
