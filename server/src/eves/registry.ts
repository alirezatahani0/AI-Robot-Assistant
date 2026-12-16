import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { CoachStore } from "../coach/store.js";
import { DEFAULT_PERSONALITY } from "../personality/defaults.js";
import { profileFromDoc } from "../personality/document.js";
import type { EveRepository } from "../personality/repository.js";
import { PersonalityStore } from "../personality/store.js";
import type { PersonalityProfile } from "../personality/types.js";

export const DEFAULT_EVE_ID = "default";

export type EveRecord = {
  id: string;
  name: string;
  store: PersonalityStore;
  coach: CoachStore;
};

export class EveRegistry {
  private readonly eves = new Map<string, EveRecord>();

  constructor(
    private readonly repo: EveRepository,
    private readonly dataDir: string,
  ) {}

  list(): Array<{ id: string; name: string }> {
    return [...this.eves.values()].map((eve) => ({ id: eve.id, name: eve.name }));
  }

  get(id: string): EveRecord | undefined {
    return this.eves.get(id);
  }

  defaultEve(): EveRecord {
    const eve = this.eves.get(DEFAULT_EVE_ID);
    if (!eve) throw new Error("default EVE is not loaded");
    return eve;
  }

  async load(): Promise<Array<{ id: string; name: string }>> {
    this.eves.clear();
    const existing = await this.repo.load(DEFAULT_EVE_ID);
    if (!existing) {
      const imported = (await this.readImport()) ?? {
        ...DEFAULT_PERSONALITY,
        traits: { ...DEFAULT_PERSONALITY.traits },
        updatedAt: new Date().toISOString(),
      };
      await this.repo.save(DEFAULT_EVE_ID, imported);
    }

    const rows = await this.repo.list();
    if (!rows.some((row) => row.id === DEFAULT_EVE_ID)) {
      rows.unshift({ id: DEFAULT_EVE_ID, name: "EVE" });
    }

    for (const row of rows) {
      const store = new PersonalityStore(row.id, this.repo);
      const profile = await store.load();
      const coach = CoachStore.forEve(join(this.dataDir, "eves"), row.id);
      await coach.load();
      this.eves.set(row.id, {
        id: row.id,
        name: profile.name || row.name,
        store,
        coach,
      });
    }
    return this.list();
  }

  private async readImport(): Promise<PersonalityProfile | null> {
    try {
      const raw = JSON.parse(await readFile(join(this.dataDir, "eves", "default.json"), "utf8")) as PersonalityProfile;
      return profileFromDoc({ _id: DEFAULT_EVE_ID, ...raw });
    } catch (err) {
      const code = (err as NodeJS.ErrnoException).code;
      if (code === "ENOENT") return null;
      throw err;
    }
  }
}
