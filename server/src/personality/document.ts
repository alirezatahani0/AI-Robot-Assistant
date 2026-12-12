import { DEFAULT_PERSONALITY } from "./defaults.js";
import { clampTrait } from "./store.js";
import { TRAIT_KEYS, type PersonalityProfile } from "./types.js";

export type EveDocument = {
  _id: string;
  name: string;
  pronouns: string;
  traits: PersonalityProfile["traits"];
  updatedAt: string;
};

export function profileFromDoc(doc: Partial<EveDocument> | null | undefined): PersonalityProfile {
  const traits = { ...DEFAULT_PERSONALITY.traits };
  const incoming = (doc?.traits ?? {}) as Partial<PersonalityProfile["traits"]>;
  for (const key of TRAIT_KEYS) {
    const value = incoming[key];
    if (typeof value === "number") traits[key] = clampTrait(value);
  }
  return {
    name: (doc?.name || DEFAULT_PERSONALITY.name).trim() || DEFAULT_PERSONALITY.name,
    pronouns: (doc?.pronouns || DEFAULT_PERSONALITY.pronouns).trim() || DEFAULT_PERSONALITY.pronouns,
    traits,
    updatedAt: doc?.updatedAt || new Date().toISOString(),
  };
}

export function docFromProfile(id: string, profile: PersonalityProfile): EveDocument {
  return {
    _id: id,
    name: profile.name,
    pronouns: profile.pronouns,
    traits: { ...profile.traits },
    updatedAt: profile.updatedAt,
  };
}
