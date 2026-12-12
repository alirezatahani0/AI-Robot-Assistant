import { MemoryHeardLogRepository, type HeardLogRepository } from "./log-repository.js";

export type HeardLogEntry = {
  id: string;
  eveId: string;
  at: string;
  text: string;
};

export class HeardLog {
  private readonly entries = new Map<string, HeardLogEntry[]>();
  private seq = 0;

  constructor(
    private readonly limit = 20,
    private readonly repo: HeardLogRepository = new MemoryHeardLogRepository(),
  ) {}

  async load(eveId: string): Promise<HeardLogEntry[]> {
    const loaded = await this.repo.list(eveId, this.limit);
    this.entries.set(eveId, loaded);
    return this.list(eveId);
  }

  async record(eveId: string, text: string): Promise<HeardLogEntry> {
    this.seq += 1;
    const entry: HeardLogEntry = {
      id: `${Date.now()}-${this.seq}`,
      eveId,
      at: new Date().toISOString(),
      text,
    };
    await this.repo.insert(entry);
    const next = [entry, ...(this.entries.get(eveId) ?? [])].slice(0, this.limit);
    this.entries.set(eveId, next);
    return entry;
  }

  list(eveId: string): HeardLogEntry[] {
    return [...(this.entries.get(eveId) ?? [])];
  }
}
