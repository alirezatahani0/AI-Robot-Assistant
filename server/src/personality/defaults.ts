import type { PersonalityProfile, TraitKey } from "./types.js";

export const DEFAULT_PERSONALITY: PersonalityProfile = {
  name: "EVE",
  pronouns: "she/her",
  traits: {
    humor: 70,
    directness: 85,
    warmth: 40,
    formality: 55,
    energy: 50,
    patience: 45,
    curiosity: 60,
    rudenessSensitivity: 80,
  },
  updatedAt: "1970-01-01T00:00:00.000Z",
};

export const TRAIT_ALIASES: Record<string, TraitKey> = {
  humor: "humor",
  funny: "humor",
  jokes: "humor",
  directness: "directness",
  strict: "directness",
  strictness: "directness",
  warmth: "warmth",
  warm: "warmth",
  formality: "formality",
  formal: "formality",
  energy: "energy",
  patience: "patience",
  curiosity: "curiosity",
  rudeness: "rudenessSensitivity",
  rudenesssensitivity: "rudenessSensitivity",
  "rudeness sensitivity": "rudenessSensitivity",
};
