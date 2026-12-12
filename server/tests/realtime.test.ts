import { EventEmitter } from "node:events";
import { describe, expect, it } from "vitest";

import { waitForSocketOpen } from "../src/realtime.js";

class FakeSocket extends EventEmitter {
  readyState = 0;
}

describe("waitForSocketOpen", () => {
  it("does not resolve while the websocket is still connecting", async () => {
    const socket = new FakeSocket();
    let settled = false;
    const pending = waitForSocketOpen(socket, 200).then(() => {
      settled = true;
    });

    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(socket.readyState).toBe(0);
    expect(settled).toBe(false);

    socket.readyState = 1;
    socket.emit("open");
    await pending;
    expect(settled).toBe(true);
  });

  it("resolves immediately when the socket is already open", async () => {
    const socket = new FakeSocket();
    socket.readyState = 1;
    await expect(waitForSocketOpen(socket, 50)).resolves.toBeUndefined();
  });

  it("rejects if the socket closes before it opens", async () => {
    const socket = new FakeSocket();
    const pending = waitForSocketOpen(socket, 200);
    socket.readyState = 3;
    socket.emit("close");
    await expect(pending).rejects.toThrow(/closed before it opened/);
  });
});
