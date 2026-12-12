import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

import { PersonalityStore } from "../personality/store.js";

export const DEFAULT_EVE_ID = "default";

export type EveRecord = {
  id: string;
  name: string;
  store: PersonalityStore;
};

type EveIndexRow = {
  id: string;
  name: string;
};

export class EveRegistry {
  private readonly eves = new Map<string, EveRecord>();

  constructor(private readonly dataDir: string) {}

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
    await mkdir(this.evesDir(), { recursive: true });
    let rows: EveIndexRow[] = [];
    try {
      rows = JSON.parse(await readFile(this.indexPath(), "utf8")) as EveIndexRow[];
    } catch (err) {
      const code = (err as NodeJS.ErrnoException).code;
      if (code !== "ENOENT") throw err;
    }

    if (!rows.some((row) => row.id === DEFAULT_EVE_ID)) {
      rows.unshift({ id: DEFAULT_EVE_ID, name: "EVE" });
    }

    this.eves.clear();
    for (const row of rows) {
      const store = new PersonalityStore(this.personalityPath(row.id));
      const profile = await store.load();
      this.eves.set(row.id, {
        id: row.id,
        name: profile.name || row.name,
        store,
      });
    }
    await this.persistIndex();
    return this.list();
  }

  private evesDir(): string {
    return join(this.dataDir, "eves");
  }

  private indexPath(): string {
    return join(this.dataDir, "eves.json");
  }

  private personalityPath(id: string): string {
    return join(this.evesDir(), `${id}.json`);
  }

  private async persistIndex(): Promise<void> {
    await mkdir(this.dataDir, { recursive: true });
    await writeFile(this.indexPath(), `${JSON.stringify(this.list(), null, 2)}\n`, "utf8");
  }
}
