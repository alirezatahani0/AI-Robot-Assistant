# EVE MongoDB Persistence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Store EVE personality in local MongoDB so dashboard edits and voice trait tools persist in `eve.eves`, while the existing Nest HTTP API stays the same.

**Architecture:** Nest connects with the official MongoDB Node driver using `MONGODB_URI`. The in-memory `PersonalityStore` remains the live profile for a voice turn. Every successful trait write replaces the matching Mongo document. JSON files are imported only when the `default` document is missing. Compass is the visual viewer.

**Tech Stack:** NestJS 12, TypeScript, official `mongodb` driver, MongoDB Community 8.0, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-12-eve-mongodb-design.md`

## Global Constraints

- Driver: official `mongodb` Node driver. Do not add Mongoose or Prisma.
- URI: `MONGODB_URI`, default `mongodb://127.0.0.1:27017`
- Database: `eve`
- Collection: `eves`
- Trait values stay integers clamped to 0–100
- `_id` is the EVE id used by `/dashboards/:id` and `/api/eves/:id`
- JSON files remain a one-time import source. After a document exists, Mongo is the live store.
- Nest fails boot if Mongo is unreachable and logs the connection error.
- A failed Mongo write returns an API error. The dashboard must not show a successful save for a failed write.
- `GET /api/health` reports process health and Mongo connectivity.
- Out of scope: auth, roles, Postgres, instruction/audio logs, dashboard UI changes.
- Do not commit unless the user asks.

## Review Focus

- Mongo is down at boot: Nest must refuse to start and log the connection error, not serve stale JSON as the live store.
- Trait patch `humor: 140` or `warmth: -4`: saved document must clamp to 100 and 0.
- Mongo already has `default` and JSON on disk is older: boot must keep the Mongo document and not overwrite it from JSON.
- Mongo write fails after a dashboard PUT: HTTP status must be 500 and GET must still return the previous traits.
- Unknown EVE id such as `kitchen`: personality routes still return 404 and must not create a Mongo document.

---

## File map

- Create: `server/src/mongo.ts` — connect, ping, collection helper
- Create: `server/src/personality/document.ts` — map Mongo docs to `PersonalityProfile` and back
- Create: `server/src/personality/repository.ts` — `EveRepository` interface plus Mongo implementation
- Modify: `server/src/personality/store.ts` — persist through the repository instead of a JSON file
- Modify: `server/src/eves/registry.ts` — load EVEs from Mongo; import JSON only when `default` is missing
- Modify: `server/src/config.ts` — add `mongoUri`
- Modify: `server/src/app.module.ts` — connect Mongo before loading the registry
- Modify: `server/src/main.ts` — fail boot on Mongo errors; log `eve.eves`
- Modify: `server/src/eves/eves.controller.ts` — health includes Mongo ping; failed writes become 500
- Modify: `server/package.json` — add `mongodb`
- Modify: `server/.env.example` — add `MONGODB_URI`
- Modify: `README.md` — Mongo start and Compass check
- Create: `server/tests/document.test.ts`
- Create: `server/tests/mongo-store.test.ts`
- Modify: `server/tests/http.test.ts` — restore dashboard assertions; add health and failed-write coverage
- Modify: `server/tests/eves.test.ts` — load registry from Mongo
- Delete: `server/tests/instructions.test.ts` — leftover from the paused instruction-log work
- Modify: `server/tests/personality.test.ts` — store tests use an in-memory repository

---

### Task 1: Clear the paused instruction-log tests

**Files:**
- Modify: `server/tests/http.test.ts`
- Delete: `server/tests/instructions.test.ts`

**Interfaces:**
- Consumes: current dashboard HTML and personality routes
- Produces: a green baseline suite with no instruction-log expectations

- [ ] **Step 1: Restore the dashboard HTML assertion and remove the instruction-log HTTP test**

In `server/tests/http.test.ts`, replace the last two tests with:

```typescript
  it("serves the dashboard page", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/`);
    expect(res.status).toBe(200);
    const html = await res.text();
    expect(html).toContain("EVE");
    expect(html).toContain("humor");
  });
```

- [ ] **Step 2: Delete the unfinished instruction-log unit test**

Delete `server/tests/instructions.test.ts`.

- [ ] **Step 3: Run the current suite**

Run: `cd /Users/alireza/Projects/Robot/server && npm test`
Expected: PASS, no missing `instruction-log` module and no `instructionLogs` assertion.

---

### Task 2: Map EVE documents

**Files:**
- Create: `server/src/personality/document.ts`
- Test: `server/tests/document.test.ts`

**Interfaces:**
- Consumes: `PersonalityProfile`, `DEFAULT_PERSONALITY`, `clampTrait`
- Produces:
  - `export type EveDocument = { _id: string; name: string; pronouns: string; traits: PersonalityProfile["traits"]; updatedAt: string }`
  - `export function profileFromDoc(doc: Partial<EveDocument> | null | undefined): PersonalityProfile`
  - `export function docFromProfile(id: string, profile: PersonalityProfile): EveDocument`

- [ ] **Step 1: Write the failing test**

```typescript
import { describe, expect, it } from "vitest";

import { DEFAULT_PERSONALITY } from "../src/personality/defaults.js";
import { docFromProfile, profileFromDoc } from "../src/personality/document.js";

describe("EVE Mongo documents", () => {
  it("clamps traits when reading a document", () => {
    const profile = profileFromDoc({
      _id: "default",
      name: "EVE",
      pronouns: "she/her",
      traits: { ...DEFAULT_PERSONALITY.traits, humor: 140, warmth: -4 },
      updatedAt: "2026-12-12T22:38:31.870Z",
    });
    expect(profile.traits.humor).toBe(100);
    expect(profile.traits.warmth).toBe(0);
  });

  it("writes the EVE id as _id", () => {
    const doc = docFromProfile("default", DEFAULT_PERSONALITY);
    expect(doc._id).toBe("default");
    expect(doc.traits.directness).toBe(85);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/alireza/Projects/Robot/server && npx vitest run tests/document.test.ts`
Expected: FAIL with cannot find `../src/personality/document.js`

- [ ] **Step 3: Write the mapper**

```typescript
import { DEFAULT_PERSONALITY } from "./defaults.js";
import { clampTrait } from "./store.js";
import { TRAIT_KEYS, type PersonalityProfile } from "./types.js";

export type EveDocument = {
  _id: string;
  name: string;
  pronouns: string;
  traits: PersonalityProfile["traits"];
  updatedAt: string;
};

export function profileFromDoc(doc: Partial<EveDocument> | null | undefined): PersonalityProfile {
  const traits = { ...DEFAULT_PERSONALITY.traits };
  const incoming = doc?.traits ?? {};
  for (const key of TRAIT_KEYS) {
    const value = incoming[key];
    if (typeof value === "number") traits[key] = clampTrait(value);
  }
  return {
    name: (doc?.name || DEFAULT_PERSONALITY.name).trim() || DEFAULT_PERSONALITY.name,
    pronouns: (doc?.pronouns || DEFAULT_PERSONALITY.pronouns).trim() || DEFAULT_PERSONALITY.pronouns,
    traits,
    updatedAt: doc?.updatedAt || new Date().toISOString(),
  };
}

export function docFromProfile(id: string, profile: PersonalityProfile): EveDocument {
  return {
    _id: id,
    name: profile.name,
    pronouns: profile.pronouns,
    traits: { ...profile.traits },
    updatedAt: profile.updatedAt,
  };
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /Users/alireza/Projects/Robot/server && npx vitest run tests/document.test.ts`
Expected: PASS

---

### Task 3: Persist PersonalityStore through a repository

**Files:**
- Create: `server/src/personality/repository.ts`
- Modify: `server/src/personality/store.ts`
- Modify: `server/tests/personality.test.ts`
- Test: `server/tests/mongo-store.test.ts`

**Interfaces:**
- Consumes: `PersonalityProfile`, `TraitPatch`, `EveDocument`, `profileFromDoc`, `docFromProfile`
- Produces:
  - `export type EveRepository = { load(id: string): Promise<PersonalityProfile | null>; save(id: string, profile: PersonalityProfile): Promise<void>; list(): Promise<Array<{ id: string; name: string }>> }`
  - `export class MemoryEveRepository implements EveRepository`
  - `PersonalityStore` constructor becomes `constructor(id: string, repo: EveRepository)`
  - `PersonalityStore.load()`, `updateTraits()`, `replace()`, `reset()`, `current()`, `onChange()` keep their current return types

- [ ] **Step 1: Write the failing store tests**

Update `server/tests/personality.test.ts` store cases to:

```typescript
import { MemoryEveRepository } from "../src/personality/repository.js";
import { PersonalityStore } from "../src/personality/store.js";

it("loads the starter EVE profile when no document exists", async () => {
  const store = new PersonalityStore("default", new MemoryEveRepository());
  const profile = await store.load();
  expect(profile.name).toBe("EVE");
  expect(profile.traits.humor).toBe(70);
});

it("clamps trait edits to 0-100 and persists them", async () => {
  const repo = new MemoryEveRepository();
  const store = new PersonalityStore("default", repo);
  await store.load();
  const updated = await store.updateTraits({ humor: 140, warmth: -4 });
  expect(updated.traits.humor).toBe(100);
  expect(updated.traits.warmth).toBe(0);
  const saved = await repo.load("default");
  expect(saved?.traits.humor).toBe(100);
  expect(saved?.traits.warmth).toBe(0);
});
```

Keep the compiler and tool tests. Tool tests should construct `new PersonalityStore("default", new MemoryEveRepository())` and `await store.load()`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/alireza/Projects/Robot/server && npx vitest run tests/personality.test.ts`
Expected: FAIL because `MemoryEveRepository` is missing and `PersonalityStore` still wants a file path.

- [ ] **Step 3: Add the repository and switch the store**

`server/src/personality/repository.ts`:

```typescript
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
```

Change `PersonalityStore` so `load()` reads `repo.load(id)` and writes the starter profile when the result is `null`. `persist()` calls `repo.save(this.id, this.profile)`. If `save` throws, do not update `this.profile` and do not emit. Keep clamp/normalize behavior.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/alireza/Projects/Robot/server && npx vitest run tests/personality.test.ts`
Expected: PASS

---

### Task 4: Mongo repository, import, and registry load

**Files:**
- Create: `server/src/mongo.ts`
- Modify: `server/src/personality/repository.ts`
- Modify: `server/src/eves/registry.ts`
- Modify: `server/src/config.ts`
- Modify: `server/package.json`
- Modify: `server/tests/eves.test.ts`
- Test: `server/tests/mongo-store.test.ts`

**Interfaces:**
- Consumes: `EveRepository`, `EveDocument`, `profileFromDoc`, `docFromProfile`, `config.dataDir`
- Produces:
  - `export async function connectMongo(uri: string): Promise<MongoClient>`
  - `export async function pingMongo(client: MongoClient): Promise<boolean>`
  - `export function eveCollection(client: MongoClient): Collection<EveDocument>`
  - `export class MongoEveRepository implements EveRepository`
  - `EveRegistry` constructor becomes `constructor(repo: EveRepository, dataDir: string)`
  - `config.mongoUri: string`

- [ ] **Step 1: Install the driver**

Run: `cd /Users/alireza/Projects/Robot/server && npm install mongodb`

- [ ] **Step 2: Write the failing Mongo tests**

```typescript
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd /Users/alireza/Projects/Robot/server && npx vitest run tests/mongo-store.test.ts`
Expected: FAIL because `connectMongo` / `MongoEveRepository` do not exist. If Mongo is down, start it first with `brew services start mongodb-community`.

- [ ] **Step 4: Implement Mongo helpers, repository, config, and registry**

`server/src/mongo.ts`:

```typescript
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
```

`MongoEveRepository.load` uses `findOne({ _id: id })` and `profileFromDoc`. `save` uses `replaceOne({ _id: id }, docFromProfile(id, profile), { upsert: true })`.

`config.mongoUri = (process.env.MONGODB_URI || "mongodb://127.0.0.1:27017").trim()`

`EveRegistry.load()`:
1. `repo.load("default")`
2. If missing, read `join(dataDir, "eves", "default.json")` when present, else starter profile, then `repo.save("default", profile)`
3. For this first ship, register only `default` plus any other documents returned by a new `repo.list()` method. Add `list(): Promise<Array<{ id: string; name: string }>>` to `EveRepository`. Memory repo lists map keys. Mongo repo lists `_id` and `name`.

Update `eves.test.ts` to construct `new EveRegistry(new MemoryEveRepository(), dir)`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd /Users/alireza/Projects/Robot/server && npx vitest run tests/mongo-store.test.ts tests/eves.test.ts tests/personality.test.ts`
Expected: PASS

---

### Task 5: Boot Nest against Mongo and expose health

**Files:**
- Modify: `server/src/app.module.ts`
- Modify: `server/src/main.ts`
- Modify: `server/src/eves/eves.controller.ts`
- Modify: `server/src/eves/eves.service.ts`
- Modify: `server/tests/http.test.ts`

**Interfaces:**
- Consumes: `connectMongo`, `pingMongo`, `eveCollection`, `MongoEveRepository`, `EveRegistry.load()`
- Produces:
  - `loadDefaultRegistry()` connects Mongo, loads the registry, and throws if connect/ping fails
  - `GET /api/health` returns `{ ok: true, mongo: true }` when ping succeeds
  - PUT personality returns 500 if `store.updateTraits` throws

- [ ] **Step 1: Write the failing health and failed-write tests**

Add to `server/tests/http.test.ts`:

```typescript
  it("reports Mongo health", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/health`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.ok).toBe(true);
    expect(body.mongo).toBe(true);
  });
```

Keep the existing unknown-EVE 404 test in `eves.test.ts`.

- [ ] **Step 2: Run the health test to verify it fails**

Run: `cd /Users/alireza/Projects/Robot/server && npx vitest run tests/http.test.ts`
Expected: FAIL because `/api/health` does not return `mongo: true`.

- [ ] **Step 3: Wire boot, health, and write errors**

`loadDefaultRegistry()` becomes:

```typescript
export async function loadDefaultRegistry(): Promise<EveRegistry> {
  const client = await connectMongo(config.mongoUri);
  const registry = new EveRegistry(new MongoEveRepository(eveCollection(client)), config.dataDir);
  await registry.load();
  return registry;
}
```

Keep the Mongo client reachable for health. Provide it on the Nest module as `MONGO_CLIENT`.

Health:

```typescript
@Get("api/health")
async health() {
  const mongo = await pingMongo(this.mongo);
  return { ok: mongo, mongo };
}
```

In `update` / `updateDefault` / `reset`, catch repository errors and throw `InternalServerErrorException("personality save failed")`.

`main.ts` logs `EVE mongo: ${config.mongoUri} db=eve collection=eves`. If `loadDefaultRegistry()` throws, print the error and `process.exit(1)`.

HTTP tests still start Nest with an in-memory registry for isolated cases, plus one Mongo-backed health check against the real local server. For the in-process Nest tests, inject a ping stub that returns true so `/api/health` can be asserted without sharing the live `eve` database. The live verification step uses the real database.

- [ ] **Step 4: Run the full suite**

Run: `cd /Users/alireza/Projects/Robot/server && npm test && npx tsc --noEmit -p tsconfig.json`
Expected: PASS and clean TypeScript.

---

### Task 6: Start Mongo, restart Nest, verify Compass data

**Files:**
- Modify: `server/.env.example`
- Modify: `README.md`

**Interfaces:**
- Consumes: running Nest on port 8787 and local Mongo
- Produces: live `eve.eves` document that matches the dashboard

- [ ] **Step 1: Document local Mongo**

Add to `server/.env.example`:

```
MONGODB_URI=mongodb://127.0.0.1:27017
```

Add to `README.md` under the Nest start lines:

```bash
brew services start mongodb-community
cd server && npm install && npm start
# Compass: mongodb://127.0.0.1:27017  database eve  collection eves
```

- [ ] **Step 2: Start Mongo if needed**

Run: `brew services start mongodb-community && mongosh --quiet --eval 'db.runCommand({ ping: 1 })'`
Expected: `{ ok: 1 }`

- [ ] **Step 3: Restart Nest**

Stop the current `tsx src/main.ts` process, then `cd /Users/alireza/Projects/Robot/server && npm start`
Expected log line includes `db=eve collection=eves`. `GET /api/health` returns `"mongo": true`.

- [ ] **Step 4: Save a trait and read it from Mongo**

Run:

```bash
curl -sS -X PUT http://127.0.0.1:8787/api/eves/default/personality \
  -H 'content-type: application/json' \
  -d '{"traits":{"energy":60}}'
mongosh --quiet --eval 'db.getSiblingDB("eve").eves.findOne({_id:"default"},{traits:1})'
```

Expected: Mongo `traits.energy` is `60`. Compass can show the same document in `eve.eves`.

- [ ] **Step 5: Confirm unknown EVE still 404**

Run: `curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8787/api/eves/kitchen/personality`
Expected: `404`
Then: `mongosh --quiet --eval 'db.getSiblingDB("eve").eves.findOne({_id:"kitchen"})'`
Expected: `null`
