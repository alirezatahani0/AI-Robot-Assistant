import net from "node:net";

import { resamplePcm16 } from "./audio.js";

const HEADER_BYTES = 8;
const OUTPUT_RATE = 24_000;

export class EspMic {
  private socket: net.Socket | null = null;

  constructor(
    private readonly host: string,
    private readonly port: number,
  ) {}

  start(onPcm: (chunk: Buffer) => void): void {
    this.stop();
    const socket = net.createConnection({ host: this.host, port: this.port });
    this.socket = socket;
    let pending = Buffer.alloc(0);
    let srcRate = 0;

    socket.on("data", (chunk: Buffer) => {
      pending = Buffer.concat([pending, chunk]);
      if (!srcRate) {
        if (pending.length < HEADER_BYTES) return;
        const magic = pending.subarray(0, 4).toString("ascii");
        srcRate = pending.readUInt32LE(4);
        pending = pending.subarray(HEADER_BYTES);
        if (magic !== "MIC1" || srcRate <= 0) {
          this.stop();
          return;
        }
      }
      const usable = pending.length - (pending.length % 2);
      if (usable <= 0) return;
      const pcm16 = pending.subarray(0, usable);
      pending = pending.subarray(usable);
      const pcm24 = resamplePcm16(pcm16, srcRate, OUTPUT_RATE);
      if (pcm24.length) onPcm(pcm24);
    });
  }

  stop(): void {
    if (!this.socket) return;
    this.socket.destroy();
    this.socket = null;
  }
}
