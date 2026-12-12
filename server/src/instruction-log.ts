import { MemoryInstructionLogRepository, type InstructionLogRepository } from "./log-repository.js";

export type InstructionLogEntry = {
  id: string;
  eveId: string;
  at: string;
  instructions: string;
};

export class InstructionLog {
  private readonly entries = new Map<string, InstructionLogEntry[]>();
  private seq = 0;

  constructor(
    private readonly limit = 20,
    private readonly repo: InstructionLogRepository = new MemoryInstructionLogRepository(),
  ) {}

  async load(eveId: string): Promise<InstructionLogEntry[]> {
    const loaded = await this.repo.list(eveId, this.limit);
    this.entries.set(eveId, loaded);
    return this.list(eveId);
  }

  async record(eveId: string, instructions: string): Promise<InstructionLogEntry> {
    this.seq += 1;
    const entry: InstructionLogEntry = {
      id: `${Date.now()}-${this.seq}`,
      eveId,
      at: new Date().toISOString(),
      instructions,
    };
    await this.repo.insert(entry);
    const next = [entry, ...(this.entries.get(eveId) ?? [])].slice(0, this.limit);
    this.entries.set(eveId, next);
    return entry;
  }

  list(eveId: string): InstructionLogEntry[] {
    return [...(this.entries.get(eveId) ?? [])];
  }
}
