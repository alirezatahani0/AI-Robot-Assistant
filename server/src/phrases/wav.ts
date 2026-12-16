export const PHRASE_RATE = 24000;

/** Wraps 24 kHz mono 16-bit PCM in a WAV header. */
export function pcmToWav(pcm: Buffer, rate = PHRASE_RATE): Buffer {
  const header = Buffer.alloc(44);
  header.write("RIFF", 0);
  header.writeUInt32LE(36 + pcm.length, 4);
  header.write("WAVE", 8);
  header.write("fmt ", 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(1, 22);
  header.writeUInt32LE(rate, 24);
  header.writeUInt32LE(rate * 2, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write("data", 36);
  header.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([header, pcm]);
}

/** Returns the PCM inside a mono 16-bit WAV, or null when the file is not one. */
export function wavToPcm(wav: Buffer): { pcm: Buffer; rate: number } | null {
  if (wav.length < 44 || wav.toString("ascii", 0, 4) !== "RIFF" || wav.toString("ascii", 8, 12) !== "WAVE") return null;
  let offset = 12;
  let rate = 0;
  let good = false;
  while (offset + 8 <= wav.length) {
    const id = wav.toString("ascii", offset, offset + 4);
    const size = wav.readUInt32LE(offset + 4);
    const body = offset + 8;
    if (id === "fmt " && body + 16 <= wav.length) {
      good = wav.readUInt16LE(body) === 1 && wav.readUInt16LE(body + 2) === 1 && wav.readUInt16LE(body + 14) === 16;
      rate = wav.readUInt32LE(body + 4);
    } else if (id === "data") {
      if (!good) return null;
      return { pcm: wav.subarray(body, Math.min(wav.length, body + size)), rate };
    }
    offset = body + size + (size % 2);
  }
  return null;
}
