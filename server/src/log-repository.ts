import type { Collection } from "mongodb";

import type { HeardLogEntry } from "./heard-log.js";
import type { InstructionLogEntry } from "./instruction-log.js";

export type InstructionLogDocument = {
  _id: string;
  eveId: string;
  at: string;
  instructions: string;
};

export type HeardLogDocument = {
  _id: string;
  eveId: string;
  at: string;
  text: string;
};

export type InstructionLogRepository = {
  insert(entry: InstructionLogEntry): Promise<void>;
  list(eveId: string, limit: number): Promise<InstructionLogEntry[]>;
};

export type HeardLogRepository = {
  insert(entry: HeardLogEntry): Promise<void>;
  list(eveId: string, limit: number): Promise<HeardLogEntry[]>;
};

export class MemoryInstructionLogRepository implements InstructionLogRepository {
  private readonly entries: InstructionLogEntry[] = [];

  async insert(entry: InstructionLogEntry): Promise<void> {
    this.entries.unshift({ ...entry });
  }

  async list(eveId: string, limit: number): Promise<InstructionLogEntry[]> {
    return this.entries.filter((entry) => entry.eveId === eveId).slice(0, limit);
  }
}

export class MemoryHeardLogRepository implements HeardLogRepository {
  private readonly entries: HeardLogEntry[] = [];

  async insert(entry: HeardLogEntry): Promise<void> {
    this.entries.unshift({ ...entry });
  }

  async list(eveId: string, limit: number): Promise<HeardLogEntry[]> {
    return this.entries.filter((entry) => entry.eveId === eveId).slice(0, limit);
  }
}

export class MongoInstructionLogRepository implements InstructionLogRepository {
  constructor(private readonly collection: Collection<InstructionLogDocument>) {}

  async insert(entry: InstructionLogEntry): Promise<void> {
    await this.collection.insertOne({
      _id: entry.id,
      eveId: entry.eveId,
      at: entry.at,
      instructions: entry.instructions,
    });
  }

  async list(eveId: string, limit: number): Promise<InstructionLogEntry[]> {
    const docs = await this.collection.find({ eveId }).sort({ at: -1 }).limit(limit).toArray();
    return docs.map((doc) => ({
      id: String(doc._id),
      eveId: doc.eveId,
      at: doc.at,
      instructions: doc.instructions,
    }));
  }
}

export class MongoHeardLogRepository implements HeardLogRepository {
  constructor(private readonly collection: Collection<HeardLogDocument>) {}

  async insert(entry: HeardLogEntry): Promise<void> {
    await this.collection.insertOne({
      _id: entry.id,
      eveId: entry.eveId,
      at: entry.at,
      text: entry.text,
    });
  }

  async list(eveId: string, limit: number): Promise<HeardLogEntry[]> {
    const docs = await this.collection.find({ eveId }).sort({ at: -1 }).limit(limit).toArray();
    return docs.map((doc) => ({
      id: String(doc._id),
      eveId: doc.eveId,
      at: doc.at,
      text: doc.text,
    }));
  }
}
