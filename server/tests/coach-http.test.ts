import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import { EveRegistry } from "../src/eves/registry.js";
import { createNestEveApp } from "../src/nest-app.js";
import { MemoryEveRepository } from "../src/personality/repository.js";

const servers: Array<{ close: () => Promise<void> }> = [];
const TOKEN = "coach-test-token";

afterEach(async () => {
  delete process.env.EVE_SESSION_TOKEN;
  while (servers.length) await servers.pop()!.close();
});

async function start() {
  process.env.EVE_SESSION_TOKEN = TOKEN;
  const dir = await mkdtemp(join(tmpdir(), "eve-coach-http-"));
  const registry = new EveRegistry(new MemoryEveRepository(), dir);
  await registry.load();
  const app = await createNestEveApp({ registry, port: 0, voiceLoop: false });
  servers.push(app);
  return { base: `http://127.0.0.1:${app.port}`, coach: registry.defaultEve().coach };
}

const post = (url: string, body: unknown, headers: Record<string, string> = {}) =>
  fetch(url, { method: "POST", headers: { "content-type": "application/json", ...headers }, body: JSON.stringify(body) });

describe("coach HTTP", () => {
  it("summarizes without leaking notes or memories", async () => {
    const { base, coach } = await start();
    coach.remember("secret thing");
    coach.crmLog("Acme", "private note");
    const res = await fetch(`${base}/api/coach`);
    expect(res.status).toBe(200);
    const text = await res.text();
    expect(text).not.toContain("secret thing");
    expect(text).not.toContain("private note");
    const body = JSON.parse(text);
    expect(body.mode).toBe("normal");
    expect(body.counts.memories).toBe(1);
    expect(body.modes.length).toBeGreaterThan(10);
  });

  it("changes mode and rejects unknown modes", async () => {
    const { base, coach } = await start();
    expect((await post(`${base}/api/coach/mode`, { mode: "breathing" })).status).toBe(201);
    expect(coach.currentMode().id).toBe("breathing");
    expect((await post(`${base}/api/coach/mode`, { mode: "nope" })).status).toBe(400);
    expect(coach.currentMode().id).toBe("breathing");
  });

  it("needs the session token for events", async () => {
    const { base, coach } = await start();
    expect((await post(`${base}/api/coach/event`, { type: "deal_won" })).status).toBe(401);
    expect((await post(`${base}/api/coach/event`, { type: "deal_won" }, { "x-eve-session": "wrong" })).status).toBe(401);
    expect(coach.scoreSummary().deals).toBe(0);
  });

  it("scores events with the token and queues the bell", async () => {
    const { base, coach } = await start();
    const headers = { "x-eve-session": TOKEN };
    const res = await post(`${base}/api/coach/event`, { type: "deal_won", account: "Acme" }, headers);
    expect(res.status).toBe(201);
    expect((await res.json()).gained).toBe(100);
    expect(coach.takeSounds()).toContain("bell");
    expect((await post(`${base}/api/coach/event`, { type: "rejection" }, headers)).status).toBe(201);
    expect((await post(`${base}/api/coach/event`, { type: "explode" }, headers)).status).toBe(400);
    expect(coach.scoreSummary()).toMatchObject({ deals: 1, rejections: 1 });
  });
});
