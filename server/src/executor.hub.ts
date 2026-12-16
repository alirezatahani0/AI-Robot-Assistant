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

export type CommandRecord = { at: string; command: string; ok: boolean; status: string };

const MAX_HISTORY = 50;

export class ExecutorHub {
  private capabilities: string[] | null = null;
  private readonly history: CommandRecord[] = [];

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
        if (this.socket === socket) {
          this.socket = null;
          this.capabilities = null;
        }
      });
    });
  }

  connected(): boolean {
    return this.socket !== null && this.socket.readyState === this.socket.OPEN;
  }

  /** What the connected helper says it can run, or null until it says. */
  commands(): string[] | null {
    return this.capabilities ? [...this.capabilities] : null;
  }

  info(): { connected: boolean; commands: number | null; history: CommandRecord[] } {
    return {
      connected: this.connected(),
      commands: this.capabilities ? this.capabilities.length : null,
      history: this.history.slice(-20).reverse(),
    };
  }

  async run(command: string, timeoutMs = commandTimeoutMs(command)): Promise<ExecutorResult> {
    const result = await this.dispatch(command, timeoutMs);
    this.history.push({
      at: new Date().toISOString(),
      command: command.slice(0, 120),
      ok: result.ok,
      status: result.status.slice(0, 160),
    });
    if (this.history.length > MAX_HISTORY) this.history.splice(0, this.history.length - MAX_HISTORY);
    return result;
  }

  private dispatch(command: string, timeoutMs: number): Promise<ExecutorResult> {
    if (!this.connected() || !this.socket) {
      return Promise.resolve({ ok: false, status: "Mac executor is not connected" });
    }
    const verb = command.split(" ", 1)[0];
    if (this.capabilities && !this.capabilities.includes(verb)) {
      return Promise.resolve({
        ok: false,
        status: `the Mac helper does not know ${verb} yet. Restart the Mac helper to load the new commands`,
      });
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
    this.capabilities = null;
    socket.send(JSON.stringify({ type: "auth", ok: true }));
  }

  private onMessage(raw: string): void {
    let message: { id?: string; ok?: boolean; status?: string; type?: string; commands?: unknown };
    try {
      message = JSON.parse(raw) as { id?: string; ok?: boolean; status?: string; type?: string; commands?: unknown };
    } catch {
      return;
    }
    if ((message as { type?: string }).type === "hello") {
      const list = (message as { commands?: unknown }).commands;
      if (Array.isArray(list)) {
        this.capabilities = list
          .filter((item): item is string => typeof item === "string" && /^[A-Z_]{2,40}$/.test(item))
          .slice(0, 300);
      }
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
