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
  const dir = await mkdtemp(join(tmpdir(), "eve-exec-sec-"));
  const registry = new EveRegistry(new MemoryEveRepository(), dir);
  await registry.load();
  const app = await createNestEveApp({ registry, port: 0, voiceLoop: false });
  servers.push(app);
  return app;
}

function executorSocket(port: number) {
  return new WebSocket(`wss://127.0.0.1:${port}/executor`, {
    ca: readFileSync(executorCertPath()),
  });
}

function waitClose(socket: WebSocket) {
  return new Promise<number>((resolve) => {
    socket.once("close", (code) => resolve(code));
    socket.once("error", () => resolve(-1));
  });
}

async function authedExecutor(port: number, token = EXECUTOR_TOKEN) {
  const socket = executorSocket(port);
  await new Promise<void>((resolve, reject) => {
    socket.once("open", () => resolve());
    socket.once("error", reject);
  });
  socket.send(JSON.stringify({ type: "auth", token }));
  const reply = await new Promise<string>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("auth reply timed out")), 1000);
    socket.once("message", (raw) => {
      clearTimeout(timer);
      resolve(String(raw));
    });
    socket.once("close", () => {
      clearTimeout(timer);
      reject(new Error("socket closed"));
    });
  });
  return { socket, reply: JSON.parse(reply) as { type?: string; ok?: boolean } };
}

async function postCommand(port: number, command: string, session?: string) {
  const headers: Record<string, string> = { "content-type": "application/json" };
  if (session) headers["x-eve-session"] = session;
  return fetch(`http://127.0.0.1:${port}/api/executor/command`, {
    method: "POST",
    headers,
    body: JSON.stringify({ command }),
  });
}

describe("executor security", () => {
  it("drops a WebSocket connection that sends no token", async () => {
    const app = await start();
    const socket = executorSocket(app.executorPort);
    await new Promise<void>((resolve, reject) => {
      socket.once("open", () => resolve());
      socket.once("error", reject);
    });
    const closed = waitClose(socket);
    socket.send(JSON.stringify({ type: "auth" }));
    await expect(closed).resolves.toBeGreaterThanOrEqual(0);
  });

  it("drops a WebSocket connection with the wrong token", async () => {
    const app = await start();
    await expect(authedExecutor(app.executorPort, "wrong-token")).rejects.toThrow(/closed|timed out/);
  });

  it("rejects commands from unauthenticated HTTP clients", async () => {
    const app = await start();
    const missing = await postCommand(app.port, "OPEN_CALENDAR");
    expect(missing.status).toBe(401);
    const wrong = await postCommand(app.port, "OPEN_CALENDAR", "wrong-session");
    expect(wrong.status).toBe(401);
  });

  it("rejects injection, oversized, and unknown commands before forwarding", async () => {
    const app = await start();
    const { socket } = await authedExecutor(app.executorPort);
    let forwarded = 0;
    socket.on("message", (raw) => {
      const message = JSON.parse(String(raw)) as { type?: string };
      if (message.type !== "auth") forwarded += 1;
    });

    const payloads = [
      "OPEN_APP Safari;id",
      "OPEN_APP ../Terminal",
      "SET_REMINDER $(whoami)",
      "SET_REMINDER tea && open Calculator",
      "OPEN_URL https://example.com;id",
      "OPEN_APP " + "A".repeat(65),
      "SET_REMINDER " + "tea ".repeat(80),
      "LOCK_SCREEN now; id",
      "WIPE_DISK",
      "SHELL id",
    ];
    for (const command of payloads) {
      const res = await postCommand(app.port, command, SESSION_TOKEN);
      expect(res.status).toBe(400);
      const body = await res.json();
      expect(body.ok).toBe(false);
    }
    expect(forwarded).toBe(0);
    socket.close();
  });

  it("rejects a plain WebSocket connection to the executor port", async () => {
    const app = await start();
    const socket = new WebSocket(`ws://127.0.0.1:${app.executorPort}/executor`);
    const closed = waitClose(socket);
    await expect(closed).resolves.toBeDefined();
  });

  it("drops a TLS client that sends a plaintext command before auth", async () => {
    const app = await start();
    const socket = executorSocket(app.executorPort);
    await new Promise<void>((resolve, reject) => {
      socket.once("open", () => resolve());
      socket.once("error", reject);
    });
    const closed = waitClose(socket);
    socket.send(JSON.stringify({ id: "1", command: "OPEN_CALENDAR" }));
    await expect(closed).resolves.toBeGreaterThanOrEqual(0);
  });
});
