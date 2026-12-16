import { randomUUID, timingSafeEqual } from "node:crypto";
import type { Server } from "node:http";
import { WebSocketServer, type WebSocket } from "ws";

import { config } from "./config.js";
import { commandTimeoutMs } from "./executor.command.js";

export type ExecutorResult = {
  ok: boolean;
  status: string;
};

type Pending = {
  resolve: (result: ExecutorResult) => void;
  timer: ReturnType<typeof setTimeout>;
};

function tokensMatch(given: string, expected: string): boolean {
  if (!given || !expected) return false;
  const left = Buffer.from(given);
  const right = Buffer.from(expected);
  if (left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}

export class ExecutorHub {
  private wss: WebSocketServer | null = null;
  private socket: WebSocket | null = null;
  private readonly pendingSockets = new Set<WebSocket>();
  private readonly pending = new Map<string, Pending>();

  attach(server: Server): void {
    this.wss = new WebSocketServer({ server, path: "/executor" });
    this.wss.on("connection", (socket) => {
      this.pendingSockets.add(socket);
      const timer = setTimeout(() => {
        if (this.pendingSockets.has(socket)) socket.close();
      }, 2000);
      socket.on("message", (raw) => this.onSocketMessage(socket, String(raw), timer));
      socket.on("close", () => {
        clearTimeout(timer);
        this.pendingSockets.delete(socket);
        if (this.socket === socket) this.socket = null;
      });
    });
  }

  connected(): boolean {
    return this.socket !== null && this.socket.readyState === this.socket.OPEN;
  }

  run(command: string, timeoutMs = commandTimeoutMs(command)): Promise<ExecutorResult> {
    if (!this.connected() || !this.socket) {
      return Promise.resolve({ ok: false, status: "Mac executor is not connected" });
    }
    const id = randomUUID();
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        resolve({ ok: false, status: "Mac executor timed out" });
      }, timeoutMs);
      this.pending.set(id, { resolve, timer });
      this.socket?.send(JSON.stringify({ id, command }));
    });
  }

  close(): void {
    for (const pending of this.pending.values()) {
      clearTimeout(pending.timer);
      pending.resolve({ ok: false, status: "Mac executor closed" });
    }
    this.pending.clear();
    this.socket?.close();
    this.socket = null;
    for (const socket of this.pendingSockets) socket.close();
    this.pendingSockets.clear();
    this.wss?.close();
    this.wss = null;
  }

  private onSocketMessage(socket: WebSocket, raw: string, timer: ReturnType<typeof setTimeout>): void {
    if (this.pendingSockets.has(socket)) {
      this.finishAuth(socket, raw, timer);
      return;
    }
    if (socket !== this.socket) return;
    this.onMessage(raw);
  }

  private finishAuth(socket: WebSocket, raw: string, timer: ReturnType<typeof setTimeout>): void {
    clearTimeout(timer);
    this.pendingSockets.delete(socket);
    let token = "";
    try {
      const message = JSON.parse(raw) as { type?: string; token?: string };
      if (message.type === "auth" && typeof message.token === "string") token = message.token;
    } catch {
      token = "";
    }
    const expected = (process.env.EVE_EXECUTOR_TOKEN || config.executorToken).trim();
    if (!tokensMatch(token, expected)) {
      socket.close();
      return;
    }
    this.socket?.close();
    this.socket = socket;
    socket.send(JSON.stringify({ type: "auth", ok: true }));
  }

  private onMessage(raw: string): void {
    let message: { id?: string; ok?: boolean; status?: string };
    try {
      message = JSON.parse(raw) as { id?: string; ok?: boolean; status?: string };
    } catch {
      return;
    }
    if (!message.id) return;
    const pending = this.pending.get(message.id);
    if (!pending) return;
    clearTimeout(pending.timer);
    this.pending.delete(message.id);
    const status = typeof message.status === "string" ? message.status.slice(0, 700) : "no status";
    pending.resolve({
      ok: message.ok === true,
      status,
    });
  }
}
