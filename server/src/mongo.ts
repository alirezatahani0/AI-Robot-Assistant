import { MongoClient, type Collection } from "mongodb";
import type { HeardLogDocument, InstructionLogDocument } from "./log-repository.js";
import type { EveDocument } from "./personality/document.js";

export async function connectMongo(uri: string): Promise<MongoClient> {
  const client = new MongoClient(uri, { serverSelectionTimeoutMS: 3000 });
  await client.connect();
  await client.db("eve").command({ ping: 1 });
  return client;
}

export async function pingMongo(client: MongoClient): Promise<boolean> {
  try {
    await client.db("eve").command({ ping: 1 });
    return true;
  } catch {
    return false;
  }
}

export function eveCollection(client: MongoClient): Collection<EveDocument> {
  return client.db("eve").collection<EveDocument>("eves");
}

export function instructionLogCollection(client: MongoClient): Collection<InstructionLogDocument> {
  return client.db("eve").collection<InstructionLogDocument>("instruction_logs");
}

export function heardLogCollection(client: MongoClient): Collection<HeardLogDocument> {
  return client.db("eve").collection<HeardLogDocument>("heard_logs");
}
