import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import { EveRegistry } from "../src/eves/registry.js";
import { createNestEveApp } from "../src/nest-app.js";
import { MemoryEveRepository } from "../src/personality/repository.js";

const servers: Array<{ close: () => Promise<void> }> = [];

afterEach(async () => {
  while (servers.length) {
    const server = servers.pop();
    if (server) await server.close();
  }
});

async function start() {
  const dir = await mkdtemp(join(tmpdir(), "eve-http-"));
  const registry = new EveRegistry(new MemoryEveRepository(), dir);
  await registry.load();
  const store = registry.defaultEve().store;
  const app = await createNestEveApp({ registry, port: 0, voiceLoop: false });
  servers.push(app);
  return { store, port: app.port };
}

describe("dashboard API", () => {
  it("returns the current personality", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/personality`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.name).toBe("EVE");
    expect(body.traits.humor).toBe(70);
  });

  it("saves dashboard edits so the next voice turn can use them", async () => {
    const { store, port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/personality`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ traits: { humor: 80, directness: 90 } }),
    });
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.traits.humor).toBe(80);
    expect(store.current().traits.directness).toBe(90);
  });

  it("serves the dashboard page", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/`);
    expect(res.status).toBe(200);
    const html = await res.text();
    expect(html).toContain("EVE");
    expect(html).toContain("humor");
    expect(html).toContain("if (!res.ok)");
    expect(html).toContain("Save failed. Traits were not stored.");
  });

  it("reports Mongo health", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/health`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.ok).toBe(true);
    expect(body.mongo).toBe(true);
  });

  it("returns 500 and keeps previous traits when a personality save fails", async () => {
    const repo = new MemoryEveRepository();
    const dir = await mkdtemp(join(tmpdir(), "eve-http-"));
    const registry = new EveRegistry(repo, dir);
    await registry.load();
    repo.save = async () => {
      throw new Error("mongo write failed");
    };
    const app = await createNestEveApp({ registry, port: 0, voiceLoop: false });
    servers.push(app);
    const put = await fetch(`http://127.0.0.1:${app.port}/api/personality`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ traits: { humor: 80 } }),
    });
    expect(put.status).toBe(500);
    const get = await fetch(`http://127.0.0.1:${app.port}/api/personality`);
    const body = await get.json();
    expect(body.traits.humor).toBe(70);
  });
});
