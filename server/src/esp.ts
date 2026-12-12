import net from "node:net";

import { applyGain, playHeader, resamplePcm16 } from "./audio.js";

export class EspClient {
  constructor(
    readonly host: string,
    readonly playPort: number,
    readonly gain: number,
  ) {}

  async waitForBoot(pollMs = 200): Promise<void> {
    while (true) {
      try {
        const res = await fetch(`http://${this.host}/ptt`, { signal: AbortSignal.timeout(2000) });
        const body = (await res.text()).trim();
        if (body === "1") return;
      } catch {
        // ESP can briefly disappear between polls.
      }
      await sleep(pollMs);
    }
  }

  async setFace(state: string): Promise<void> {
    const url = `http://${this.host}/face?state=${encodeURIComponent(state)}`;
    const res = await fetch(url, { signal: AbortSignal.timeout(2500) });
    if (!res.ok) throw new Error(`ESP face HTTP ${res.status}`);
  }

  async playPcm24(pcm24: Buffer): Promise<void> {
    let pcm = resamplePcm16(pcm24, 24_000, 16_000);
    pcm = applyGain(pcm, this.gain);
    const chunkBytes = 16_000 * 2 * 2;
    for (let offset = 0; offset < pcm.length; offset += chunkBytes) {
      const piece = pcm.subarray(offset, Math.min(pcm.length, offset + chunkBytes));
      if (piece.length < 2) break;
      await this.pushPlay(piece);
    }
  }

  private pushPlay(pcm: Buffer): Promise<void> {
    return new Promise((resolve, reject) => {
      const socket = net.createConnection({ host: this.host, port: this.playPort });
      let buf = Buffer.alloc(0);
      let stage: "recv" | "ok" = "recv";
      const fail = (err: Error) => {
        socket.destroy();
        reject(err);
      };
      socket.setTimeout(45_000);
      socket.on("timeout", () => fail(new Error("ESP play timeout")));
      socket.on("error", fail);
      socket.on("connect", () => {
        socket.write(playHeader(pcm.length));
      });
      socket.on("data", (chunk: Buffer) => {
        buf = Buffer.concat([buf, chunk]);
        const text = buf.toString("ascii");
        if (stage === "recv") {
          if (text.includes("ERR") || text.includes("MEM")) {
            fail(new Error(`ESP rejected play: ${text.trim()}`));
            return;
          }
          if (text.toLowerCase().includes("recv")) {
            stage = "ok";
            buf = Buffer.alloc(0);
            socket.write(pcm);
          }
          return;
        }
        if (text.includes("OK")) {
          socket.end();
          resolve();
        } else if (text.includes("ERR")) {
          fail(new Error(`ESP play finished with ${text.trim()}`));
        }
      });
    });
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
