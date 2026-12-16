import { timingSafeEqual } from "node:crypto";
import type { Server } from "node:http";
import { WebSocketServer, type RawData, type WebSocket } from "ws";

import { applyGain, resamplePcm16 } from "./audio.js";
import { config } from "./config.js";

const MIC_FRAME = 1;
const PLAY_FRAME = 2;
const PIECE_BYTES = 4096;
const MAX_BUFFERED = 64 * 1024;
const MAX_MISSED_PONGS = 2;

export type RobotStatus = {
  connected: boolean;
  id: string | null;
  ip: string | null;
  lastSeen: number | null;
};

export type RobotHubOptions = {
  token?: string;
  gain?: number;
  helloTimeoutMs?: number;
  pingMs?: number;
};

type PendingPlay = {
  resolve: () => void;
  reject: (err: Error) => void;
  timer: ReturnType<typeof setTimeout>;
};

function tokensMatch(given: unknown, expected: string): boolean {
  if (typeof given !== "string" || !given || !expected) return false;
  const left = Buffer.from(given);
  const right = Buffer.from(expected);
  if (left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export class RobotHub {
  private readonly token: string;
  private gain: number;
  private readonly helloTimeoutMs: number;
  private readonly pingMs: number;
  private wss: WebSocketServer | null = null;
  private socket: WebSocket | null = null;
  private info: { id: string | null; ip: string | null } = { id: null, ip: null };
  private lastSeen: number | null = null;
  private touchWaiters: Array<() => void> = [];
  private connectListeners: Array<() => void> = [];
  private micHandler: ((pcm24: Buffer) => void) | null = null;
  private play: PendingPlay | null = null;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private warnedNoToken = false;
  private language: string | null = null;

  constructor(options: RobotHubOptions = {}) {
    this.token = (options.token ?? config.robotToken).trim();
    this.gain = options.gain ?? config.espGain;
    this.helloTimeoutMs = options.helloTimeoutMs ?? 2000;
    this.pingMs = options.pingMs ?? 5000;
  }

  attach(server: Server): void {
    this.wss = new WebSocketServer({ server, path: "/robot", maxPayload: 256 * 1024 });
    this.wss.on("connection", (socket) => this.onConnection(socket));
  }

  close(): void {
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.pingTimer = null;
    this.failPlay(new Error("robot hub closed"));
    for (const waiter of this.touchWaiters) waiter();
    this.touchWaiters = [];
    for (const client of this.wss?.clients ?? []) client.terminate();
    this.wss?.close();
    this.wss = null;
    this.socket = null;
  }

  connected(): boolean {
    return this.socket !== null && this.socket.readyState === this.socket.OPEN;
  }

  /** Called every time a robot finishes the hello. */
  onConnected(listener: () => void): void {
    this.connectListeners.push(listener);
  }

  /** Tells the robot which language Eve is speaking, so its own stored lines (Wi-Fi lost and so on) match. */
  setLanguage(language: string): void {
    if (!/^[a-z]{2}$/.test(language) || language === this.language) return;
    this.language = language;
    this.sendText({ t: "lang", v: language });
  }

  getGain(): number {
    return this.gain;
  }

  setGain(gain: number): void {
    if (Number.isFinite(gain)) this.gain = Math.max(0.3, Math.min(4, gain));
  }

  status(): RobotStatus {
    return {
      connected: this.connected(),
      id: this.connected() ? this.info.id : null,
      ip: this.connected() ? this.info.ip : null,
      lastSeen: this.lastSeen,
    };
  }

  waitForTouch(): Promise<void> {
    return new Promise((resolve) => this.touchWaiters.push(resolve));
  }

  /** Like waitForTouch, but the caller can stop waiting without leaving a stale waiter behind. */
  waitForTouchCancelable(): { promise: Promise<void>; cancel: () => void } {
    let waiter: (() => void) | null = null;
    const promise = new Promise<void>((resolve) => {
      waiter = resolve;
      this.touchWaiters.push(resolve);
    });
    return {
      promise,
      cancel: () => {
        this.touchWaiters = this.touchWaiters.filter((item) => item !== waiter);
      },
    };
  }

  async setFace(state: string): Promise<void> {
    this.sendText({ t: "face", state });
  }

  readonly mic = {
    start: (onPcm: (pcm24: Buffer) => void): void => {
      this.micHandler = onPcm;
      this.sendText({ t: "mic", on: true });
    },
    stop: (): void => {
      this.micHandler = null;
      this.sendText({ t: "mic", on: false });
    },
  };

  async playPcm24(pcm24: Buffer): Promise<void> {
    if (pcm24.length < 2) return;
    const socket = this.socket;
    if (!socket || !this.connected()) throw new Error("robot not connected");

    const pcm16 = applyGain(resamplePcm16(pcm24, 24_000, 16_000), this.gain);
    const bytes = pcm16.length - (pcm16.length % 2);
    const seconds = bytes / 2 / 16_000;

    const done = new Promise<void>((resolve, reject) => {
      const timer = setTimeout(
        () => this.failPlay(new Error("robot did not finish playback")),
        Math.ceil(seconds * 1000) + 10_000,
      );
      this.play = { resolve, reject, timer };
    });
    done.catch(() => undefined);

    try {
      this.sendText({ t: "play_begin", bytes });
      for (let offset = 0; offset < bytes; offset += PIECE_BYTES) {
        while (socket.bufferedAmount > MAX_BUFFERED) {
          if (this.socket !== socket || !this.connected()) throw new Error("robot disconnected during playback");
          await sleep(10);
        }
        if (this.socket !== socket || !this.connected()) throw new Error("robot disconnected during playback");
        const piece = pcm16.subarray(offset, Math.min(bytes, offset + PIECE_BYTES));
        socket.send(Buffer.concat([Buffer.from([PLAY_FRAME]), piece]));
      }
      this.sendText({ t: "play_end" });
    } catch (err) {
      this.failPlay(err instanceof Error ? err : new Error(String(err)));
    }
    await done;
  }

  private sendText(message: Record<string, unknown>): void {
    if (!this.socket || this.socket.readyState !== this.socket.OPEN) return;
    this.socket.send(JSON.stringify(message));
  }

  private failPlay(err: Error): void {
    const play = this.play;
    if (!play) return;
    this.play = null;
    clearTimeout(play.timer);
    play.reject(err);
  }

  private finishPlay(): void {
    const play = this.play;
    if (!play) return;
    this.play = null;
    clearTimeout(play.timer);
    play.resolve();
  }

  private onConnection(socket: WebSocket): void {
    let authed = false;
    const helloTimer = setTimeout(() => {
      if (!authed) socket.close(1008, "hello required");
    }, this.helloTimeoutMs);

    socket.on("message", (raw: RawData, isBinary: boolean) => {
      if (!authed) {
        if (isBinary) {
          socket.close(1008, "hello required");
          return;
        }
        const message = this.parse(raw);
        if (!message || message.t !== "hello") {
          socket.close(1008, "hello required");
          return;
        }
        if (!this.token) {
          if (!this.warnedNoToken) {
            this.warnedNoToken = true;
            console.error("Robot link: ROBOT_TOKEN is not set, so every robot is refused.");
          }
          socket.close(1008, "not configured");
          return;
        }
        if (!tokensMatch(message.token, this.token)) {
          console.error("Robot link: a robot was refused (bad token).");
          socket.close(1008, "bad token");
          return;
        }
        authed = true;
        clearTimeout(helloTimer);
        this.accept(socket, message);
        return;
      }

      this.lastSeen = Date.now();
      if (isBinary) {
        this.onBinary(Buffer.isBuffer(raw) ? raw : Buffer.concat(raw as Buffer[]));
        return;
      }
      const message = this.parse(raw);
      if (!message) return;
      if (message.t === "touch") this.onTouch();
      else if (message.t === "play_done") this.finishPlay();
    });

    socket.on("pong", () => {
      this.misses = 0;
      this.lastSeen = Date.now();
    });

    socket.on("close", () => {
      clearTimeout(helloTimer);
      if (this.socket === socket) {
        this.socket = null;
        if (this.pingTimer) clearInterval(this.pingTimer);
        this.pingTimer = null;
        this.failPlay(new Error("robot disconnected during playback"));
        console.log("Robot link: robot disconnected.");
      }
    });

    socket.on("error", () => undefined);
  }

  private misses = 0;

  private accept(socket: WebSocket, hello: Record<string, unknown>): void {
    const previous = this.socket;
    this.socket = socket;
    if (previous && previous !== socket) {
      this.failPlay(new Error("robot replaced by a newer connection"));
      previous.close(1000, "replaced");
    }
    this.info = {
      id: typeof hello.id === "string" ? hello.id.slice(0, 64) : null,
      ip: typeof hello.ip === "string" ? hello.ip.slice(0, 45) : null,
    };
    this.lastSeen = Date.now();
    this.misses = 0;
    console.log(`Robot link: ${this.info.id ?? "robot"} connected from ${this.info.ip ?? "unknown address"}.`);
    this.sendText({ t: "hello_ok" });
    if (this.language) this.sendText({ t: "lang", v: this.language });
    if (this.micHandler) this.sendText({ t: "mic", on: true });
    for (const listener of this.connectListeners) {
      try {
        listener();
      } catch (err) {
        console.error(`Robot connect listener failed: ${String(err)}`);
      }
    }

    if (this.pingTimer) clearInterval(this.pingTimer);
    this.pingTimer = setInterval(() => {
      if (this.socket !== socket) return;
      if (this.misses >= MAX_MISSED_PONGS) {
        socket.terminate();
        return;
      }
      this.misses += 1;
      socket.ping();
    }, this.pingMs);
  }

  private onBinary(frame: Buffer): void {
    if (frame.length < 3 || frame[0] !== MIC_FRAME || !this.micHandler) return;
    const body = frame.subarray(1, 1 + ((frame.length - 1) & ~1));
    const pcm24 = resamplePcm16(body, 16_000, 24_000);
    if (pcm24.length) this.micHandler(pcm24);
  }

  private onTouch(): void {
    if (this.touchWaiters.length === 0) {
      this.sendText({ t: "face", state: "idle" });
      return;
    }
    const waiters = this.touchWaiters;
    this.touchWaiters = [];
    for (const waiter of waiters) waiter();
  }

  private parse(raw: RawData): Record<string, unknown> | null {
    try {
      const value: unknown = JSON.parse(String(raw));
      return value && typeof value === "object" && !Array.isArray(value)
        ? (value as Record<string, unknown>)
        : null;
    } catch {
      return null;
    }
  }
}
