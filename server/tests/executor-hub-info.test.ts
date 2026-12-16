import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import WebSocket from "ws";

import { ExecutorHub } from "../src/executor.hub.js";

const TOKEN = "hub-info-token";
let http: Server;
let hub: ExecutorHub;
let port = 0;

beforeEach(async () => {
  process.env.EVE_EXECUTOR_TOKEN = TOKEN;
  http = createServer();
  hub = new ExecutorHub();
  hub.attach(http);
  await new Promise<void>((resolve) => http.listen(0, "127.0.0.1", resolve));
  port = (http.address() as AddressInfo).port;
});

afterEach(async () => {
  hub.close();
  await new Promise<void>((resolve) => http.close(() => resolve()));
});

async function helper(commands?: string[]): Promise<WebSocket> {
  const socket = new WebSocket(`ws://127.0.0.1:${port}/executor`);
  await new Promise<void>((resolve, reject) => {
    socket.once("open", () => resolve());
    socket.once("error", reject);
  });
  const authed = new Promise<void>((resolve) => socket.once("message", () => resolve()));
  socket.send(JSON.stringify({ type: "auth", token: TOKEN }));
  await authed;
  if (commands) socket.send(JSON.stringify({ type: "hello", commands }));
  await new Promise((resolve) => setTimeout(resolve, 50));
  return socket;
}

describe("executor hub capabilities and history", () => {
  it("remembers what the helper says it can run", async () => {
    const socket = await helper(["OPEN_CALENDAR", "GET_TIME"]);
    expect(hub.commands()).toEqual(["OPEN_CALENDAR", "GET_TIME"]);
    expect(hub.info().commands).toBe(2);
    socket.close();
  });

  it("ignores junk in the command list", async () => {
    const socket = await helper(["GET_TIME", "rm -rf /", "x".repeat(100), "A"]);
    expect(hub.commands()).toEqual(["GET_TIME"]);
    socket.close();
  });

  it("says plainly when the helper is too old for a command", async () => {
    const socket = await helper(["OPEN_CALENDAR"]);
    const result = await hub.run("GET_TIME");
    expect(result.ok).toBe(false);
    expect(result.status).toMatch(/does not know GET_TIME/);
    expect(result.status).toMatch(/restart/i);
    socket.close();
  });

  it("still forwards commands when the helper has not listed its commands", async () => {
    const socket = await helper();
    const seen = new Promise<string>((resolve) =>
      socket.once("message", (raw) => resolve(String(JSON.parse(String(raw)).command))),
    );
    void hub.run("GET_TIME");
    await expect(seen).resolves.toBe("GET_TIME");
    socket.close();
  });

  it("keeps a history of commands and results, newest first", async () => {
    const socket = await helper(["GET_TIME", "GET_BATTERY"]);
    socket.on("message", (raw) => {
      const message = JSON.parse(String(raw)) as { id: string; command: string };
      socket.send(JSON.stringify({ id: message.id, ok: true, status: `done ${message.command}` }));
    });
    await hub.run("GET_TIME");
    await hub.run("GET_BATTERY");
    await hub.run("GET_DISK");
    const history = hub.info().history;
    expect(history.map((row) => row.command)).toEqual(["GET_DISK", "GET_BATTERY", "GET_TIME"]);
    expect(history[1]).toMatchObject({ ok: true, status: "done GET_BATTERY" });
    expect(history[0].ok).toBe(false);
    socket.close();
  });

  it("forgets the list when the helper disconnects", async () => {
    const socket = await helper(["GET_TIME"]);
    socket.close();
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(hub.commands()).toBeNull();
    expect(hub.info().connected).toBe(false);
  });

  it("caps the history", async () => {
    for (let i = 0; i < 60; i += 1) await hub.run("GET_TIME");
    expect(hub.info().history.length).toBeLessThanOrEqual(20);
  });
});
