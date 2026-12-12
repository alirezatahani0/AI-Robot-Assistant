import { PcmPreroll } from "./preroll.js";

type SessionEvent = { type?: string };

type SessionEvents = {
  on: (event: "event", listener: (event: SessionEvent) => void) => void;
};

export class RealtimeMicPipe {
  private readonly gate: PcmPreroll;
  private readonly preroll: PcmPreroll;

  constructor(send: (chunk: Buffer) => void) {
    this.gate = new PcmPreroll(send);
    this.preroll = new PcmPreroll((chunk) => this.gate.push(chunk));
  }

  push(chunk: Buffer): void {
    this.preroll.push(chunk);
  }

  onSocketOpen(): void {
    this.preroll.open();
  }

  onSessionUpdated(): void {
    this.gate.open();
  }
}

export function flushAudioOnSessionUpdated(rt: SessionEvents, pipe: RealtimeMicPipe): void {
  rt.on("event", (event) => {
    if (event.type === "session.updated") pipe.onSessionUpdated();
  });
}
