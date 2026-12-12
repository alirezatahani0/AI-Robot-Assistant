import { DEFAULT_PERSONALITY } from "./defaults.js";
import type { EveRepository } from "./repository.js";
import { TRAIT_KEYS, type PersonalityProfile, type TraitKey, type TraitPatch } from "./types.js";

export type PersonalityListener = (profile: PersonalityProfile) => void;

export function clampTrait(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(100, Math.round(value)));
}

function cloneProfile(profile: PersonalityProfile): PersonalityProfile {
  return {
    name: profile.name,
    pronouns: profile.pronouns,
    traits: { ...profile.traits },
    updatedAt: profile.updatedAt,
  };
}

function normalize(raw: Partial<PersonalityProfile> | null | undefined): PersonalityProfile {
  const traits = { ...DEFAULT_PERSONALITY.traits };
  const incoming = (raw?.traits ?? {}) as Partial<PersonalityProfile["traits"]>;
  for (const key of TRAIT_KEYS) {
    const value = incoming[key];
    if (typeof value === "number") traits[key] = clampTrait(value);
  }
  return {
    name: (raw?.name || DEFAULT_PERSONALITY.name).trim() || DEFAULT_PERSONALITY.name,
    pronouns: (raw?.pronouns || DEFAULT_PERSONALITY.pronouns).trim() || DEFAULT_PERSONALITY.pronouns,
    traits,
    updatedAt: raw?.updatedAt || new Date().toISOString(),
  };
}

export class PersonalityStore {
  private profile: PersonalityProfile = cloneProfile(DEFAULT_PERSONALITY);
  private readonly listeners = new Set<PersonalityListener>();

  constructor(
    private readonly id: string,
    private readonly repo: EveRepository,
  ) {}

  current(): PersonalityProfile {
    return cloneProfile(this.profile);
  }

  onChange(listener: PersonalityListener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  async load(): Promise<PersonalityProfile> {
    const loaded = await this.repo.load(this.id);
    if (loaded) {
      this.profile = normalize(loaded);
      return this.current();
    }
    this.profile = {
      ...cloneProfile(DEFAULT_PERSONALITY),
      updatedAt: new Date().toISOString(),
    };
    await this.persist();
    return this.current();
  }

  async updateTraits(patch: TraitPatch): Promise<PersonalityProfile> {
    const next = this.current();
    for (const key of TRAIT_KEYS) {
      const value = patch[key];
      if (typeof value === "number") next.traits[key] = clampTrait(value);
    }
    next.updatedAt = new Date().toISOString();
    await this.repo.save(this.id, next);
    this.profile = next;
    this.emit();
    return this.current();
  }

  async replace(profile: PersonalityProfile): Promise<PersonalityProfile> {
    const next = {
      ...normalize(profile),
      updatedAt: new Date().toISOString(),
    };
    await this.repo.save(this.id, next);
    this.profile = next;
    this.emit();
    return this.current();
  }

  async reset(): Promise<PersonalityProfile> {
    return this.replace({
      ...cloneProfile(DEFAULT_PERSONALITY),
      updatedAt: new Date().toISOString(),
    });
  }

  private async persist(): Promise<void> {
    await this.repo.save(this.id, this.profile);
  }

  private emit(): void {
    const snapshot = this.current();
    for (const listener of this.listeners) listener(snapshot);
  }
}

export function isTraitKey(value: string): value is TraitKey {
  return (TRAIT_KEYS as readonly string[]).includes(value);
}
