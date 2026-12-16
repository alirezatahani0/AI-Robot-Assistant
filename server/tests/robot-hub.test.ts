import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterEach, describe, expect, it } from "vitest";
import WebSocket from "ws";

import { RobotHub } from "../src/robot-hub.js";

const TOKEN = "test-robot-token";
const cleanups: Array<() => Promise<void> | void> = [];

afterEach(async () => {
  while (cleanups.length) await cleanups.pop()?.();
});

async function startHub(options: ConstructorParameters<typeof RobotHub>[0] = {}) {
  const server: Server = createServer();
  const hub = new RobotHub({ token: TOKEN, gain: 1, helloTimeoutMs: 300, pingMs: 60_000, ...options });
  hub.attach(server);
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = (server.address() as AddressInfo).port;
  cleanups.push(async () => {
    hub.close();
    await new Promise<void>((resolve) => server.close(() => resolve()));
  });
  return { hub, port };
}

type Robot = {
  ws: WebSocket;
  texts: Array<Record<string, unknown>>;
  bins: Buffer[];
  closed: Promise<number>;
  send: (message: Record<string, unknown>) => void;
  waitText: (type: string) => Promise<Record<string, unknown>>;
};

function connect(port: number): Robot {
  const ws = new WebSocket(`ws://127.0.0.1:${port}/robot`);
  const texts: Array<Record<string, unknown>> = [];
  const bins: Buffer[] = [];
  const waiters: Array<{ type: string; resolve: (m: Record<string, unknown>) => void }> = [];
  ws.on("message", (raw, isBinary) => {
    if (isBinary) {
      bins.push(Buffer.from(raw as Buffer));
      return;
    }
    const message = JSON.parse(String(raw)) as Record<string, unknown>;
    texts.push(message);
    for (let i = waiters.length - 1; i >= 0; i -= 1) {
      if (waiters[i].type === message.t) waiters.splice(i, 1)[0].resolve(message);
    }
  });
  const closed = new Promise<number>((resolve) => ws.on("close", (code) => resolve(code)));
  cleanups.push(() => ws.terminate());
  return {
    ws,
    texts,
    bins,
    closed,
    send: (message) => ws.send(JSON.stringify(message)),
    waitText: (type) =>
      new Promise((resolve) => {
        const seen = texts.find((m) => m.t === type);
        if (seen) resolve(seen);
        else waiters.push({ type, resolve });
      }),
  };
}

async function hello(port: number, extra: Record<string, unknown> = {}) {
  const robot = connect(port);
  await new Promise<void>((resolve) => robot.ws.once("open", () => resolve()));
  robot.send({ t: "hello", id: "robot-bringup", fw: "link-1", ip: "192.168.0.103", token: TOKEN, ...extra });
  return robot;
}

function pcm16(samples: number[]): Buffer {
  const out = Buffer.alloc(samples.length * 2);
  samples.forEach((s, i) => out.writeInt16LE(s, i * 2));
  return out;
}

const tick = (ms = 40) => new Promise((resolve) => setTimeout(resolve, ms));

describe("RobotHub connection", () => {
  it("accepts a good hello and reports the robot", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    expect(hub.connected()).toBe(true);
    expect(hub.status()).toMatchObject({ connected: true, id: "robot-bringup", ip: "192.168.0.103" });
    expect(hub.status().lastSeen).toBeTypeOf("number");
  });

  it("closes a robot with the wrong token and never reports it connected", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port, { token: "nope" });
    await robot.closed;
    expect(hub.connected()).toBe(false);
  });

  it("closes a robot that does not say hello in time", async () => {
    const { hub, port } = await startHub();
    const robot = connect(port);
    await robot.closed;
    expect(hub.connected()).toBe(false);
  });

  it("refuses every robot when no token is configured", async () => {
    const { hub, port } = await startHub({ token: "" });
    const robot = await hello(port, { token: "" });
    await robot.closed;
    expect(hub.connected()).toBe(false);
  });

  it("ignores audio sent before hello and closes the socket", async () => {
    const { hub, port } = await startHub();
    const robot = connect(port);
    await new Promise<void>((resolve) => robot.ws.once("open", () => resolve()));
    robot.ws.send(Buffer.concat([Buffer.from([1]), pcm16([1, 2, 3])]));
    await robot.closed;
    expect(hub.connected()).toBe(false);
  });

  it("survives bad JSON and unknown message types", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    robot.ws.send("{not json");
    robot.send({ t: "something-else" });
    robot.ws.send(Buffer.from([9, 9, 9]));
    await tick();
    expect(hub.connected()).toBe(true);
  });

  it("lets a newer valid robot replace the older one", async () => {
    const { hub, port } = await startHub();
    const first = await hello(port);
    await first.waitText("hello_ok");
    const second = await hello(port, { id: "robot-two" });
    await second.waitText("hello_ok");
    await first.closed;
    expect(hub.status().id).toBe("robot-two");
  });

  it("drops a robot that stops answering pings", async () => {
    const { hub, port } = await startHub({ pingMs: 30 });
    const ws = new WebSocket(`ws://127.0.0.1:${port}/robot`, { autoPong: false });
    cleanups.push(() => ws.terminate());
    const closed = new Promise<void>((resolve) => ws.on("close", () => resolve()));
    await new Promise<void>((resolve) => ws.once("open", () => resolve()));
    ws.send(JSON.stringify({ t: "hello", id: "quiet", fw: "x", ip: "1.2.3.4", token: TOKEN }));
    await closed;
    expect(hub.connected()).toBe(false);
  });

  it("reports disconnected after the robot leaves", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    robot.ws.close();
    await robot.closed;
    await tick();
    expect(hub.connected()).toBe(false);
    expect(hub.status().connected).toBe(false);
  });
});

describe("RobotHub connect listeners", () => {
  it("calls every listener once per connection, even if one throws", async () => {
    const { hub, port } = await startHub();
    let calls = 0;
    hub.onConnected(() => {
      throw new Error("bad listener");
    });
    hub.onConnected(() => {
      calls += 1;
    });
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    expect(calls).toBe(1);
    expect(hub.connected()).toBe(true);
  });

  it("does not call them for a robot with a bad token", async () => {
    const { hub, port } = await startHub();
    let calls = 0;
    hub.onConnected(() => {
      calls += 1;
    });
    const ws = new WebSocket(`ws://127.0.0.1:${port}/robot`);
    await new Promise<void>((resolve) => ws.on("open", () => resolve()));
    ws.send(JSON.stringify({ t: "hello", token: "wrong", id: "x", ip: "1.2.3.4" }));
    await new Promise((resolve) => ws.on("close", resolve));
    expect(calls).toBe(0);
  });
});

describe("RobotHub touch and face", () => {
  it("resolves waitForTouch when the robot touches", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const touched = hub.waitForTouch();
    robot.send({ t: "touch" });
    await expect(touched).resolves.toBeUndefined();
  });

  it("a cancelled touch wait is gone, so the touch answers with the idle face instead", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const wait = hub.waitForTouchCancelable();
    wait.cancel();
    robot.send({ t: "touch" });
    expect((await robot.waitText("face")).state).toBe("idle");
  });

  it("a cancelable touch wait still resolves on a touch", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const wait = hub.waitForTouchCancelable();
    robot.send({ t: "touch" });
    await expect(wait.promise).resolves.toBeUndefined();
  });

  it("answers a touch nobody is waiting for with the idle face", async () => {
    const { port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    robot.send({ t: "touch" });
    const face = await robot.waitText("face");
    expect(face.state).toBe("idle");
  });

  it("sends face states to the robot", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    await hub.setFace("speak");
    const face = await robot.waitText("face");
    expect(face.state).toBe("speak");
  });

  it("does nothing when the face is set with no robot connected", async () => {
    const { hub } = await startHub();
    await expect(hub.setFace("listen")).resolves.toBeUndefined();
  });
});

describe("RobotHub mic", () => {
  it("turns the mic on, delivers 24 kHz audio, and turns it off", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const chunks: Buffer[] = [];
    hub.mic.start((pcm) => chunks.push(pcm));
    const on = await robot.waitText("mic");
    expect(on.on).toBe(true);
    const input = pcm16(Array.from({ length: 1600 }, (_, i) => (i % 200) * 10));
    robot.ws.send(Buffer.concat([Buffer.from([1]), input]));
    await tick(80);
    const bytes = chunks.reduce((sum, c) => sum + c.length, 0);
    expect(bytes).toBeGreaterThan(1600 * 2 * 1.4);
    expect(bytes).toBeLessThan(1600 * 2 * 1.6);
    hub.mic.stop();
    await tick();
    expect(robot.texts.filter((m) => m.t === "mic").pop()?.on).toBe(false);
  });

  it("drops mic frames after stop", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const chunks: Buffer[] = [];
    hub.mic.start((pcm) => chunks.push(pcm));
    hub.mic.stop();
    robot.ws.send(Buffer.concat([Buffer.from([1]), pcm16([1, 2, 3, 4])]));
    await tick();
    expect(chunks.length).toBe(0);
  });

  it("asks for the mic again when the robot reconnects mid-turn", async () => {
    const { hub, port } = await startHub();
    const first = await hello(port);
    await first.waitText("hello_ok");
    hub.mic.start(() => {});
    await first.waitText("mic");
    first.ws.close();
    await first.closed;
    const second = await hello(port);
    const on = await second.waitText("mic");
    expect(on.on).toBe(true);
  });
});

describe("RobotHub playback", () => {
  it("sends reply audio in paced pieces and finishes on play_done", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const pcm24 = pcm16(Array.from({ length: 24_000 }, (_, i) => (i % 100) * 100));
    const playing = hub.playPcm24(pcm24);
    const begin = await robot.waitText("play_begin");
    expect(begin.bytes).toBe(32_000);
    await robot.waitText("play_end");
    robot.send({ t: "play_done" });
    await playing;
    expect(robot.bins.every((b) => b[0] === 2 && b.length - 1 <= 4096)).toBe(true);
    expect(robot.bins.reduce((sum, b) => sum + b.length - 1, 0)).toBe(32_000);
  });

  it("applies the speaker gain before sending", async () => {
    const { hub, port } = await startHub({ gain: 2 });
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const playing = hub.playPcm24(pcm16(new Array(240).fill(1000)));
    await robot.waitText("play_end");
    robot.send({ t: "play_done" });
    await playing;
    const sent = Buffer.concat(robot.bins.map((b) => b.subarray(1)));
    expect(sent.readInt16LE(sent.length / 2)).toBe(2000);
  });

  it("finishes empty audio without waiting for the robot", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    await expect(hub.playPcm24(Buffer.alloc(0))).resolves.toBeUndefined();
  });

  it("rejects playback when no robot is connected", async () => {
    const { hub } = await startHub();
    await expect(hub.playPcm24(pcm16([1, 2, 3, 4]))).rejects.toThrow(/not connected/i);
  });

  it("rejects playback when the robot drops before play_done", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    const playing = hub.playPcm24(pcm16(new Array(2400).fill(500)));
    const assertion = expect(playing).rejects.toThrow(/robot/i);
    await robot.waitText("play_begin");
    robot.ws.close();
    await assertion;
  });

  it("ignores a stray play_done when nothing is playing", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    robot.send({ t: "play_done" });
    await tick();
    expect(hub.connected()).toBe(true);
  });
});

describe("RobotHub language", () => {
  it("tells a connected robot the language, and again when a robot connects later", async () => {
    const { hub, port } = await startHub();
    const first = await hello(port);
    await first.waitText("hello_ok");
    hub.setLanguage("fa");
    expect(await first.waitText("lang")).toMatchObject({ v: "fa" });

    const second = await hello(port);
    expect(await second.waitText("lang")).toMatchObject({ v: "fa" });
  });

  it("sends nothing until a language is set, ignores repeats and bad codes", async () => {
    const { hub, port } = await startHub();
    const robot = await hello(port);
    await robot.waitText("hello_ok");
    hub.setLanguage("farsi");
    hub.setLanguage("fa");
    hub.setLanguage("fa");
    await tick();
    expect(robot.texts.filter((m) => m.t === "lang")).toHaveLength(1);
  });
});
