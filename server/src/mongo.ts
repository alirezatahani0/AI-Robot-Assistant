import { MongoClient, type Collection } from "mongodb";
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
