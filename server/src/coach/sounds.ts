// Small sounds made in code, played through the robot speaker as 24 kHz mono 16-bit PCM.

const RATE = 24000;

function tone(freqs: number[], seconds: number, decay: number, start = 0, total = seconds): Int16Array {
  const out = new Int16Array(Math.round(total * RATE));
  const from = Math.round(start * RATE);
  const length = Math.round(seconds * RATE);
  for (let i = 0; i < length && from + i < out.length; i += 1) {
    const t = i / RATE;
    let sample = 0;
    for (const freq of freqs) sample += Math.sin(2 * Math.PI * freq * t);
    const attack = Math.min(1, t / 0.005);
    const envelope = attack * Math.exp(-decay * t);
    out[from + i] = Math.round((sample / freqs.length) * envelope * 0.55 * 32767);
  }
  return out;
}

function mix(...parts: Int16Array[]): Int16Array {
  const length = Math.max(...parts.map((part) => part.length));
  const out = new Int16Array(length);
  for (let i = 0; i < length; i += 1) {
    let sum = 0;
    for (const part of parts) sum += part[i] ?? 0;
    out[i] = Math.max(-32768, Math.min(32767, sum));
  }
  return out;
}

function toBuffer(samples: Int16Array): Buffer {
  return Buffer.from(samples.buffer, samples.byteOffset, samples.byteLength);
}

/** A bright bell: two strikes with partials that fade over about a second and a half. */
export function bellPcm24(): Buffer {
  const strike = (start: number) => tone([880, 1320, 1760], 1.2, 4, start, 1.6);
  return toBuffer(mix(strike(0), strike(0.35)));
}

/** A short rising arpeggio for a level up. */
export function levelUpPcm24(): Buffer {
  const notes = [523.25, 659.25, 783.99, 1046.5];
  return toBuffer(mix(...notes.map((freq, i) => tone([freq, freq * 2], 0.35, 6, i * 0.12, 0.9))));
}

/** Three quick notes used as a walk-on theme. */
export function themePcm24(): Buffer {
  const notes = [392, 523.25, 659.25, 784];
  return toBuffer(mix(...notes.map((freq, i) => tone([freq, freq * 1.5], 0.28, 7, i * 0.14, 1))));
}

/** A soft two note chime that says a heads-up is coming. */
export function chimePcm24(): Buffer {
  return toBuffer(mix(tone([660], 0.5, 6, 0, 1), tone([880], 0.6, 5, 0.25, 1)));
}

export const SOUNDS: Record<string, () => Buffer> = {
  bell: bellPcm24,
  level_up: levelUpPcm24,
  theme: themePcm24,
  chime: chimePcm24,
};

export function soundPcm24(name: string): Buffer | null {
  const make = SOUNDS[name];
  return make ? make() : null;
}
