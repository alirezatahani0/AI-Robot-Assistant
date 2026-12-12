import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { MongoClient } from "mongodb";

import { HeardLog } from "../src/heard-log.js";
import { InstructionLog } from "../src/instruction-log.js";
import { connectMongo } from "../src/mongo.js";
import { MongoHeardLogRepository, MongoInstructionLogRepository } from "../src/log-repository.js";

const uri = process.env.MONGODB_URI || "mongodb://127.0.0.1:27017";
let client: MongoClient;

beforeAll(async () => {
  client = await connectMongo(uri);
});

afterAll(async () => {
  await client.close();
});

describe("Mongo turn logs", () => {
  it("reloads saved OpenAI instructions after a new log instance", async () => {
    const dbName = `eve_test_${Date.now()}_instructions`;
    const repo = new MongoInstructionLogRepository(client.db(dbName).collection("instruction_logs"));
    const first = new InstructionLog(20, repo);
    await first.record("default", "You are EVE. Humor is 20/100.");
    const second = new InstructionLog(20, repo);
    await second.load("default");
    expect(second.list("default").map((entry) => entry.instructions)).toEqual([
      "You are EVE. Humor is 20/100.",
    ]);
    await client.db(dbName).dropDatabase();
  });

  it("reloads saved heard text after a new log instance", async () => {
    const dbName = `eve_test_${Date.now()}_heard`;
    const repo = new MongoHeardLogRepository(client.db(dbName).collection("heard_logs"));
    const first = new HeardLog(20, repo);
    await first.record("default", "set energy to 60");
    const second = new HeardLog(20, repo);
    await second.load("default");
    expect(second.list("default").map((entry) => entry.text)).toEqual(["set energy to 60"]);
    await client.db(dbName).dropDatabase();
  });
});
