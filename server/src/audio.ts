export function resamplePcm16(pcm: Buffer, srcRate: number, dstRate: number): Buffer {
  if (srcRate === dstRate || pcm.length < 2) return pcm;
  const srcSamples = Math.floor(pcm.length / 2);
  const duration = srcSamples / srcRate;
  const dstSamples = Math.max(1, Math.round(duration * dstRate));
  const out = Buffer.alloc(dstSamples * 2);
  for (let i = 0; i < dstSamples; i += 1) {
    const srcPos = (i * (srcSamples - 1)) / Math.max(1, dstSamples - 1);
    const left = Math.floor(srcPos);
    const right = Math.min(srcSamples - 1, left + 1);
    const frac = srcPos - left;
    const a = pcm.readInt16LE(left * 2);
    const b = pcm.readInt16LE(right * 2);
    out.writeInt16LE(Math.round(a + (b - a) * frac), i * 2);
  }
  return out;
}

export function playHeader(byteLength: number): Buffer {
  const header = Buffer.alloc(8);
  header.write("PLAY", 0, "ascii");
  header.writeUInt32LE(byteLength, 4);
  return header;
}

export function applyGain(pcm: Buffer, gain: number): Buffer {
  const out = Buffer.alloc(pcm.length);
  for (let i = 0; i < pcm.length; i += 2) {
    const sample = Math.max(-32768, Math.min(32767, Math.round(pcm.readInt16LE(i) * gain)));
    out.writeInt16LE(sample, i);
  }
  return out;
}
