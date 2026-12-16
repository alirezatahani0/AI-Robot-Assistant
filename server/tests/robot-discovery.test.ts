import dgram from "node:dgram";
import { afterEach, describe, expect, it } from "vitest";

import { RobotDiscovery } from "../src/robot-discovery.js";

const cleanups: Array<() => Promise<void> | void> = [];

afterEach(async () => {
  while (cleanups.length) await cleanups.pop()?.();
});

async function start(wsPort = 8787) {
  const discovery = new RobotDiscovery();
  const port = await discovery.start(0, wsPort);
  cleanups.push(() => discovery.close());
  return { discovery, port };
}

function ask(port: number, payload: string, waitMs = 250): Promise<string | null> {
  return new Promise((resolve) => {
    const client = dgram.createSocket("udp4");
    const timer = setTimeout(() => {
      client.close();
      resolve(null);
    }, waitMs);
    client.on("message", (msg) => {
      clearTimeout(timer);
      client.close();
      resolve(msg.toString("utf8"));
    });
    client.send(payload, port, "127.0.0.1");
  });
}

describe("RobotDiscovery", () => {
  it("answers EVE? with the server port", async () => {
    const { port } = await start(8787);
    expect(await ask(port, "EVE?")).toBe("EVE! 8787");
  });

  it("ignores anything else", async () => {
    const { port } = await start();
    expect(await ask(port, "hello")).toBeNull();
    expect(await ask(port, "")).toBeNull();
    expect(await ask(port, "EVE?" + "x".repeat(2000))).toBeNull();
  });

  it("frees the port on close", async () => {
    const discovery = new RobotDiscovery();
    const port = await discovery.start(0, 8787);
    await discovery.close();
    expect(await ask(port, "EVE?")).toBeNull();
  });

  it("can be closed twice", async () => {
    const discovery = new RobotDiscovery();
    await discovery.start(0, 8787);
    await discovery.close();
    await expect(discovery.close()).resolves.toBeUndefined();
  });
});
