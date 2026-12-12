import { spawn, type ChildProcess } from "node:child_process";

export class MacMic {
  private proc: ChildProcess | null = null;

  constructor(private readonly device: string) {}

  start(onPcm: (chunk: Buffer) => void): void {
    this.stop();
    this.proc = spawn(
      "ffmpeg",
      [
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "avfoundation",
        "-i",
        `:${this.device}`,
        "-ac",
        "1",
        "-ar",
        "24000",
        "-f",
        "s16le",
        "pipe:1",
      ],
      { stdio: ["ignore", "pipe", "pipe"] },
    );
    this.proc.stdout?.on("data", (chunk: Buffer) => onPcm(chunk));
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
