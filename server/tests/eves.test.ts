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
  const dir = await mkdtemp(join(tmpdir(), "eve-reg-"));
  const registry = new EveRegistry(new MemoryEveRepository(), dir);
  await registry.load();
  const app = await createNestEveApp({ registry, port: 0, voiceLoop: false });
  servers.push(app);
  return { registry, port: app.port };
}

describe("EVE registry", () => {
  it("creates the default EVE on first load", async () => {
    const dir = await mkdtemp(join(tmpdir(), "eve-reg-"));
    const registry = new EveRegistry(new MemoryEveRepository(), dir);
    const eves = await registry.load();
    expect(eves).toHaveLength(1);
    expect(eves[0]?.id).toBe("default");
    expect(eves[0]?.name).toBe("EVE");
  });
});

describe("per-EVE dashboard API", () => {
  it("lists the default EVE", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/eves`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.eves[0].id).toBe("default");
  });

  it("reads and writes personality for one EVE id", async () => {
    const { registry, port } = await start();
    const getRes = await fetch(`http://127.0.0.1:${port}/api/eves/default/personality`);
    expect(getRes.status).toBe(200);
    const putRes = await fetch(`http://127.0.0.1:${port}/api/eves/default/personality`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ traits: { humor: 80 } }),
    });
    expect(putRes.status).toBe(200);
    expect(registry.get("default")?.store.current().traits.humor).toBe(80);
  });

  it("serves a dashboard route for one EVE", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/dashboards/default`);
    expect(res.status).toBe(200);
    const html = await res.text();
    expect(html).toContain("EVE");
  });

  it("returns 404 for an unknown EVE", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/eves/kitchen/personality`);
    expect(res.status).toBe(404);
  });
});
