import { readFileSync } from "node:fs";
import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import WebSocket from "ws";

import { EveRegistry } from "../src/eves/registry.js";
import { createNestEveApp } from "../src/nest-app.js";
import { executorCertPath } from "../src/executor.tls.js";
import { MemoryEveRepository } from "../src/personality/repository.js";

const EXECUTOR_TOKEN = "executor-test-token";
const SESSION_TOKEN = "eve-session-test-token";

const servers: Array<{ close: () => Promise<void> }> = [];

beforeEach(() => {
  process.env.EVE_EXECUTOR_TOKEN = EXECUTOR_TOKEN;
  process.env.EVE_SESSION_TOKEN = SESSION_TOKEN;
});

afterEach(async () => {
  while (servers.length) {
    const server = servers.pop();
    if (server) await server.close();
  }
});

async function start() {
  const dir = await mkdtemp(join(tmpdir(), "eve-exec-"));
  const registry = new EveRegistry(new MemoryEveRepository(), dir);
  await registry.load();
  const app = await createNestEveApp({ registry, port: 0, voiceLoop: false });
  servers.push(app);
  return app;
}

function connectExecutor(port: number, reply: (command: string) => { ok: boolean; status: string }) {
  return new Promise<WebSocket>((resolve, reject) => {
    const socket = new WebSocket(`wss://127.0.0.1:${port}/executor`, {
      ca: readFileSync(executorCertPath()),
    });
    socket.once("open", () => {
      socket.send(JSON.stringify({ type: "auth", token: EXECUTOR_TOKEN }));
    });
    socket.once("error", reject);
    socket.on("message", (raw) => {
      const message = JSON.parse(String(raw)) as { type?: string; id?: string; command?: string; ok?: boolean };
      if (message.type === "auth") {
        if (message.ok) resolve(socket);
        else reject(new Error("executor auth failed"));
        return;
      }
      const result = reply(message.command || "");
      socket.send(JSON.stringify({ id: message.id, ok: result.ok, status: result.status }));
    });
  });
}

describe("mac executor channel", () => {
  it("forwards a command to the connected Mac app and returns its result", async () => {
    const app = await start();
    const socket = await connectExecutor(app.executorPort, (command) => ({
      ok: true,
      status: `ran ${command}`,
    }));

    const res = await fetch(`http://127.0.0.1:${app.port}/api/executor/command`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-eve-session": SESSION_TOKEN },
      body: JSON.stringify({ command: "OPEN_CALENDAR" }),
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true, status: "ran OPEN_CALENDAR" });
    socket.close();
  });

  it("returns an error when no Mac executor is connected", async () => {
    const app = await start();
    const res = await fetch(`http://127.0.0.1:${app.port}/api/executor/command`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-eve-session": SESSION_TOKEN },
      body: JSON.stringify({ command: "OPEN_NOTES" }),
    });
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body.ok).toBe(false);
    expect(body.status).toMatch(/executor/i);
  });
});
