export const TRAIT_KEYS = [
  "humor",
  "directness",
  "warmth",
  "formality",
  "energy",
  "patience",
  "curiosity",
  "rudenessSensitivity",
] as const;

export type TraitKey = (typeof TRAIT_KEYS)[number];

export type TraitMap = Record<TraitKey, number>;

export type PersonalityProfile = {
  name: string;
  pronouns: string;
  traits: TraitMap;
  updatedAt: string;
};

export type TraitPatch = Partial<Record<TraitKey, number>>;
