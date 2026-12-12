import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import { EveRegistry } from "../src/eves/registry.js";
import { HeardLog } from "../src/heard-log.js";
import { InstructionLog } from "../src/instruction-log.js";
import { createNestEveApp } from "../src/nest-app.js";
import { MemoryEveRepository } from "../src/personality/repository.js";

const servers: Array<{ close: () => Promise<void> }> = [];

afterEach(async () => {
  while (servers.length) {
    const server = servers.pop();
    if (server) await server.close();
  }
});

async function start(instructionLog = new InstructionLog(), heardLog = new HeardLog()) {
  const dir = await mkdtemp(join(tmpdir(), "eve-http-"));
  const registry = new EveRegistry(new MemoryEveRepository(), dir);
  await registry.load();
  const store = registry.defaultEve().store;
  const app = await createNestEveApp({ registry, port: 0, voiceLoop: false, instructionLog, heardLog });
  servers.push(app);
  return { store, port: app.port, instructionLog, heardLog };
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
    expect(html).toContain("side-nav");
    expect(html).toContain("Logs");
    expect(html).toContain("/logs/heard");
    expect(html).toContain("/logs/instructions");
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

  it("returns an empty instruction log before any Realtime turn", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/eves/default/instructions`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.logs).toEqual([]);
  });

  it("returns recorded OpenAI instructions newest first", async () => {
    const instructionLog = new InstructionLog();
    const { port } = await start(instructionLog);
    await instructionLog.record("default", "You are EVE. Humor is 20/100.");
    const res = await fetch(`http://127.0.0.1:${port}/api/eves/default/instructions`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.logs).toHaveLength(1);
    expect(body.logs[0].instructions).toBe("You are EVE. Humor is 20/100.");
  });

  it("serves the instruction log page", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/dashboards/default/instructions`);
    expect(res.status).toBe(200);
    const html = await res.text();
    expect(html).toContain("OpenAI instructions");
    expect(html).toContain("instructionLogs");
    expect(html).toContain("side-nav");
    expect(html).toContain("Logs");
  });

  it("serves the instructions page under the logs section", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/dashboards/default/logs/instructions`);
    expect(res.status).toBe(200);
    const html = await res.text();
    expect(html).toContain("OpenAI instructions");
  });

  it("returns an empty heard-text log before any Realtime turn", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/api/eves/default/heard`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.logs).toEqual([]);
  });

  it("returns recorded heard text newest first", async () => {
    const heardLog = new HeardLog();
    const { port } = await start(new InstructionLog(), heardLog);
    await heardLog.record("default", "set energy to 60");
    const res = await fetch(`http://127.0.0.1:${port}/api/eves/default/heard`);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.logs).toHaveLength(1);
    expect(body.logs[0].text).toBe("set energy to 60");
  });

  it("serves the heard-text log page under the logs section", async () => {
    const { port } = await start();
    const res = await fetch(`http://127.0.0.1:${port}/dashboards/default/logs/heard`);
    expect(res.status).toBe(200);
    const html = await res.text();
    expect(html).toContain("Heard text");
    expect(html).toContain("heardLogs");
    expect(html).toContain("sidecar transcript is off");
    expect(html).toContain("side-nav");
  });
});
