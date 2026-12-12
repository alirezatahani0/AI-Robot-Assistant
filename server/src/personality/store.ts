import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname } from "node:path";

import { DEFAULT_PERSONALITY } from "./defaults.js";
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

  constructor(private readonly path: string) {}

  current(): PersonalityProfile {
    return cloneProfile(this.profile);
  }

  onChange(listener: PersonalityListener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  async load(): Promise<PersonalityProfile> {
    try {
      const raw = JSON.parse(await readFile(this.path, "utf8")) as PersonalityProfile;
      this.profile = normalize(raw);
    } catch (err) {
      const code = (err as NodeJS.ErrnoException).code;
      if (code !== "ENOENT") throw err;
      this.profile = {
        ...cloneProfile(DEFAULT_PERSONALITY),
        updatedAt: new Date().toISOString(),
      };
      await this.persist();
    }
    return this.current();
  }

  async updateTraits(patch: TraitPatch): Promise<PersonalityProfile> {
    const next = this.current();
    for (const key of TRAIT_KEYS) {
      const value = patch[key];
      if (typeof value === "number") next.traits[key] = clampTrait(value);
    }
    next.updatedAt = new Date().toISOString();
    this.profile = next;
    await this.persist();
    this.emit();
    return this.current();
  }

  async replace(profile: PersonalityProfile): Promise<PersonalityProfile> {
    this.profile = {
      ...normalize(profile),
      updatedAt: new Date().toISOString(),
    };
    await this.persist();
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
    await mkdir(dirname(this.path), { recursive: true });
    await writeFile(this.path, `${JSON.stringify(this.profile, null, 2)}\n`, "utf8");
  }

  private emit(): void {
    const snapshot = this.current();
    for (const listener of this.listeners) listener(snapshot);
  }
}

export function isTraitKey(value: string): value is TraitKey {
  return (TRAIT_KEYS as readonly string[]).includes(value);
}
