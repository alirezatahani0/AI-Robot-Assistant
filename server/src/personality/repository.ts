import type { Collection } from "mongodb";

import { docFromProfile, profileFromDoc, type EveDocument } from "./document.js";
import type { PersonalityProfile } from "./types.js";

export type EveRepository = {
  load(id: string): Promise<PersonalityProfile | null>;
  save(id: string, profile: PersonalityProfile): Promise<void>;
  list(): Promise<Array<{ id: string; name: string }>>;
};

export class MemoryEveRepository implements EveRepository {
  private readonly docs = new Map<string, PersonalityProfile>();

  async load(id: string): Promise<PersonalityProfile | null> {
    const profile = this.docs.get(id);
    return profile ? { ...profile, traits: { ...profile.traits } } : null;
  }

  async save(id: string, profile: PersonalityProfile): Promise<void> {
    this.docs.set(id, { ...profile, traits: { ...profile.traits } });
  }

  async list(): Promise<Array<{ id: string; name: string }>> {
    return [...this.docs.entries()].map(([id, profile]) => ({ id, name: profile.name }));
  }
}

export class MongoEveRepository implements EveRepository {
  constructor(private readonly collection: Collection<EveDocument>) {}

  async load(id: string): Promise<PersonalityProfile | null> {
    const doc = await this.collection.findOne({ _id: id });
    return doc ? profileFromDoc(doc) : null;
  }

  async save(id: string, profile: PersonalityProfile): Promise<void> {
    await this.collection.replaceOne({ _id: id }, docFromProfile(id, profile), { upsert: true });
  }

  async list(): Promise<Array<{ id: string; name: string }>> {
    const docs = await this.collection.find({}, { projection: { name: 1 } }).toArray();
    return docs.map((doc) => ({ id: String(doc._id), name: doc.name || "EVE" }));
  }
}
