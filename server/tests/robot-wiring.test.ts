import dgram from "node:dgram";
import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import WebSocket from "ws";

import { EveRegistry } from "../src/eves/registry.js";
import { createNestEveApp } from "../src/nest-app.js";
import { MemoryEveRepository } from "../src/personality/repository.js";
import { RobotHub } from "../src/robot-hub.js";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const TOKEN = "wiring-token";
const closers: Array<() => Promise<void> | void> = [];

afterEach(async () => {
  while (closers.length) await closers.pop()?.();
});

async function start() {
  const dir = await mkdtemp(join(tmpdir(), "eve-robot-"));
  const registry = new EveRegistry(new MemoryEveRepository(), dir);
  await registry.load();
  const robotHub = new RobotHub({ token: TOKEN, gain: 1 });
  const app = await createNestEveApp({ registry, port: 0, voiceLoop: false, robotHub });
  closers.push(() => app.close());
  return app;
}

function ask(port: number): Promise<string | null> {
  return new Promise((resolve) => {
    const client = dgram.createSocket("udp4");
    const timer = setTimeout(() => {
      client.close();
      resolve(null);
    }, 400);
    client.on("message", (msg) => {
      clearTimeout(timer);
      client.close();
      resolve(msg.toString("utf8"));
    });
    client.send("EVE?", port, "127.0.0.1");
  });
}

describe("robot link wiring", () => {
  it("reports the robot in /api/status once it says hello", async () => {
    const app = await start();
    const before = await (await fetch(`http://127.0.0.1:${app.port}/api/status`)).json();
    expect(before.robot).toMatchObject({ connected: false });

    const ws = new WebSocket(`ws://127.0.0.1:${app.port}/robot`);
    closers.push(() => ws.terminate());
    await new Promise<void>((resolve) => ws.once("open", () => resolve()));
    const ok = new Promise<void>((resolve) =>
      ws.on("message", (raw) => {
        if (JSON.parse(String(raw)).t === "hello_ok") resolve();
      }),
    );
    ws.send(JSON.stringify({ t: "hello", id: "robot-bringup", fw: "link-1", ip: "192.168.0.50", token: TOKEN }));
    await ok;

    const after = await (await fetch(`http://127.0.0.1:${app.port}/api/status`)).json();
    expect(after.robot).toMatchObject({ connected: true, id: "robot-bringup", ip: "192.168.0.50" });
    expect(JSON.stringify(after)).not.toContain(TOKEN);
  });

  it("answers robot discovery with the server port", async () => {
    const app = await start();
    expect(app.discoveryPort).toBeGreaterThan(0);
    expect(await ask(app.discoveryPort)).toBe(`EVE! ${app.port}`);
  });

  it("drives voice turns from the robot link, not from an address", async () => {
    const voice = await readFile(join(ROOT, "src/voice.ts"), "utf8");
    const realtime = await readFile(join(ROOT, "src/realtime.ts"), "utf8");
    expect(voice).toContain("RobotHub");
    expect(voice).not.toContain("EspClient");
    expect(voice).not.toContain("EspMic");
    expect(voice).not.toContain("new MacMic");
    expect(voice).not.toContain("espHost");
    expect(realtime).not.toContain("MacMic");
  });

  it("tells the user to speak toward the robot mic and that no address is needed", async () => {
    const guide = await readFile(join(ROOT, "..", "docs/user-guide.md"), "utf8");
    expect(guide).toMatch(/robot mic/i);
    expect(guide).toMatch(/Speak toward the robot/);
    expect(guide).not.toMatch(/listens with the Mac mic/);
    expect(guide).toMatch(/ROBOT_TOKEN/);
    expect(guide).not.toMatch(/ROBOT_ESP_HOST/);
  });
});
