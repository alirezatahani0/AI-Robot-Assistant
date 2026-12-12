function floatToS16(sample: number): number {
  const clipped = Math.max(-1, Math.min(1, sample));
  return Math.max(-32768, Math.min(32767, Math.round(clipped * 32767)));
}

export function resampleF32leToS16le(input: Buffer, srcRate: number, dstRate: number): Buffer {
  const srcSamples = Math.floor(input.length / 4);
  if (srcSamples === 0) return Buffer.alloc(0);

  if (srcRate === dstRate) {
    const out = Buffer.alloc(srcSamples * 2);
    for (let i = 0; i < srcSamples; i += 1) {
      out.writeInt16LE(floatToS16(input.readFloatLE(i * 4)), i * 2);
    }
    return out;
  }

  const dstSamples = Math.max(1, Math.round((srcSamples / srcRate) * dstRate));
  const out = Buffer.alloc(dstSamples * 2);
  for (let i = 0; i < dstSamples; i += 1) {
    const srcPos = (i * (srcSamples - 1)) / Math.max(1, dstSamples - 1);
    const left = Math.floor(srcPos);
    const right = Math.min(srcSamples - 1, left + 1);
    const frac = srcPos - left;
    const a = input.readFloatLE(left * 4);
    const b = input.readFloatLE(right * 4);
    out.writeInt16LE(floatToS16(a + (b - a) * frac), i * 2);
  }
  return out;
}

export class F32leToS16leResampler {
  private pending = Buffer.alloc(0);
  private consumed = 0;
  private produced = 0;

  constructor(
    private readonly srcRate: number,
    private readonly dstRate: number,
  ) {}

  push(chunk: Buffer): Buffer {
    this.pending = Buffer.concat([this.pending, chunk]);
    return this.drain(false);
  }

  flush(): Buffer {
    return this.drain(true);
  }

  private drain(final: boolean): Buffer {
    const available = Math.floor(this.pending.length / 4);
    if (available === 0) return Buffer.alloc(0);

    const totalSrc = this.consumed + available;
    const target = final
      ? Math.max(this.produced, Math.round((totalSrc / this.srcRate) * this.dstRate))
      : Math.max(this.produced, Math.floor((Math.max(0, totalSrc - 1) / this.srcRate) * this.dstRate));
    const count = target - this.produced;
    if (count <= 0) return Buffer.alloc(0);

    const out = Buffer.alloc(count * 2);
    for (let i = 0; i < count; i += 1) {
      const srcPos = ((this.produced + i) * this.srcRate) / this.dstRate;
      const local = srcPos - this.consumed;
      const left = Math.max(0, Math.min(available - 1, Math.floor(local)));
      const right = Math.min(available - 1, left + 1);
      const frac = Math.max(0, Math.min(1, local - left));
      const a = this.pending.readFloatLE(left * 4);
      const b = this.pending.readFloatLE(right * 4);
      out.writeInt16LE(floatToS16(a + (b - a) * frac), i * 2);
    }

    this.produced = target;
    const keepFrom = final ? available : Math.max(0, Math.floor(((this.produced * this.srcRate) / this.dstRate) - this.consumed) - 1);
    if (keepFrom > 0) {
      this.pending = this.pending.subarray(keepFrom * 4);
      this.consumed += keepFrom;
    }
    return out;
  }
}
