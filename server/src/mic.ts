import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { existsSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { F32leToS16leResampler } from "./mic-resample.js";

const SERVER_ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const HELPER_SRC = join(SERVER_ROOT, "native", "mac-mic.swift");
const HELPER_BIN = join(SERVER_ROOT, "native", "mac-mic");
const HEADER_BYTES = 8;
const OUTPUT_RATE = 24_000;

export function macMicHelperPaths(): { source: string; binary: string } {
  return { source: HELPER_SRC, binary: HELPER_BIN };
}

export function ensureMacMicHelper(): string {
  const needsBuild =
    !existsSync(HELPER_BIN) ||
    !existsSync(HELPER_SRC) ||
    statSync(HELPER_BIN).mtimeMs < statSync(HELPER_SRC).mtimeMs;
  if (needsBuild) {
    const built = spawnSync("swiftc", ["-O", HELPER_SRC, "-o", HELPER_BIN], {
      encoding: "utf8",
    });
    if (built.status !== 0) {
      throw new Error(`Mac mic helper build failed: ${built.stderr || built.stdout || "swiftc error"}`);
    }
  }
  return HELPER_BIN;
}

export class MacMic {
  private proc: ChildProcess | null = null;

  constructor(private readonly device: string) {}

  start(onPcm: (chunk: Buffer) => void): void {
    this.stop();
    void this.device;
    const helper = ensureMacMicHelper();
    this.proc = spawn(helper, [], {
      stdio: ["ignore", "pipe", "pipe"],
    });

    let pending = Buffer.alloc(0);
    let resampler: F32leToS16leResampler | null = null;

    this.proc.stdout?.on("data", (chunk: Buffer) => {
      pending = Buffer.concat([pending, chunk]);
      if (!resampler) {
        if (pending.length < HEADER_BYTES) return;
        const magic = pending.subarray(0, 4).toString("ascii");
        const srcRate = pending.readUInt32LE(4);
        pending = pending.subarray(HEADER_BYTES);
        if (magic !== "EVE1" || srcRate <= 0) {
          console.error(`Mic: unexpected capture header ${magic} ${srcRate}`);
          this.stop();
          return;
        }
        resampler = new F32leToS16leResampler(srcRate, OUTPUT_RATE);
      }
      const usable = pending.length - (pending.length % 4);
      if (usable <= 0) return;
      const pcm = resampler.push(pending.subarray(0, usable));
      pending = pending.subarray(usable);
      if (pcm.length) onPcm(pcm);
    });

    this.proc.stderr?.on("data", (chunk: Buffer) => {
      const text = chunk.toString("utf8").trim();
      if (text) console.error(`Mic: ${text}`);
    });
  }

  stop(): void {
    if (!this.proc) return;
    this.proc.kill("SIGTERM");
    this.proc = null;
  }
}
