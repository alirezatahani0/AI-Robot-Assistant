export class PcmPreroll {
  private readonly held: Buffer[] = [];
  private ready = false;

  constructor(private readonly send: (chunk: Buffer) => void) {}

  push(chunk: Buffer): void {
    if (!this.ready) {
      this.held.push(chunk);
      return;
    }
    this.send(chunk);
  }

  open(): void {
    if (this.ready) return;
    this.ready = true;
    while (this.held.length) {
      const chunk = this.held.shift();
      if (chunk) this.send(chunk);
    }
  }
}
