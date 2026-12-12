import { mkdtemp, writeFile, mkdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { MongoClient } from "mongodb";

import { connectMongo, eveCollection } from "../src/mongo.js";
import { MongoEveRepository } from "../src/personality/repository.js";
import { EveRegistry } from "../src/eves/registry.js";
import { DEFAULT_PERSONALITY } from "../src/personality/defaults.js";

const uri = process.env.MONGODB_URI || "mongodb://127.0.0.1:27017";
let client: MongoClient;

beforeAll(async () => {
  client = await connectMongo(uri);
});

afterAll(async () => {
  await client.close();
});

describe("Mongo EVE repository", () => {
  it("saves and loads a clamped default profile", async () => {
    const dbName = `eve_test_${Date.now()}`;
    const repo = new MongoEveRepository(client.db(dbName).collection("eves"));
    await repo.save("default", {
      ...DEFAULT_PERSONALITY,
      traits: { ...DEFAULT_PERSONALITY.traits, humor: 100 },
      updatedAt: "2026-12-12T22:38:31.870Z",
    });
    const loaded = await repo.load("default");
    expect(loaded?.traits.humor).toBe(100);
    await client.db(dbName).dropDatabase();
  });

  it("imports JSON only when default is missing", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-import-"));
    await mkdir(join(dir, "eves"), { recursive: true });
    await writeFile(
      join(dir, "eves", "default.json"),
      JSON.stringify({ ...DEFAULT_PERSONALITY, traits: { ...DEFAULT_PERSONALITY.traits, humor: 11 } }),
    );
    const dbName = `eve_test_${Date.now()}_import`;
    const repo = new MongoEveRepository(client.db(dbName).collection("eves"));
    await repo.save("default", {
      ...DEFAULT_PERSONALITY,
      traits: { ...DEFAULT_PERSONALITY.traits, humor: 80 },
      updatedAt: "2026-12-12T22:38:31.870Z",
    });
    const registry = new EveRegistry(repo, dir);
    await registry.load();
    expect(registry.defaultEve().store.current().traits.humor).toBe(80);
    await client.db(dbName).dropDatabase();
  });
});
