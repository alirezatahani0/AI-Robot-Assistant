import { spawn } from "node:child_process";

// Shared by generate-phrases.ts and voice-samples.ts so every voice is compared with the same prompt and processing.
export const STYLE: Record<string, string> = {
  en: "Voice of Eve, a warm, quick, playful desk robot. Natural and short. Do not add any words.",
  fa:
    "Voice of Eve, a warm, quick, playful desk robot. Speak as a native Persian (Farsi) speaker born and raised in Tehran, " +
    "in casual spoken Tehrani Persian (لهجه تهرانی). Use authentic Persian phonetics: " +
    "a tapped/trilled 'r', the uvular 'gh/q' sound (ق، غ), the 'kh' sound (خ), a glottal stop for ع and ئ, " +
    "crisp Persian vowels, and natural Persian rhythm, stress and intonation. " +
    "Absolutely no English or American accent, no foreign accent, no English-style 'r' or vowels. " +
    "Her name is Eve, written in Latin letters in the text. Always pronounce it as the English name Eve, /iːv/, rhyming with 'leave', exactly like the first syllable of 'evening' (EEV). Never say 'Ayo', 'Ivo' or 'Yo'. " +
    "Sound like a young woman chatting naturally in Tehran. Speak at a quick, lively, brisk conversational pace, clearly faster than careful reading, " +
    "with no slow-motion drawl, no long pauses and no stretched vowels. Short and natural. Do not add any words.",
};

// The Persian voice comes out slow, so speed it up (pitch stays the same) and cut the silence at both ends. Needs ffmpeg.
export const TEMPO: Record<string, number> = { en: 1, fa: Number(process.env.ROBOT_PHRASE_FA_TEMPO) || 1.3 };

export function tidy(pcm: Buffer, tempo: number): Promise<Buffer> {
  const cut = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05";
  const filter = `${cut},areverse,${cut},areverse${tempo !== 1 ? `,atempo=${tempo}` : ""}`;
  return new Promise((resolve, reject) => {
    const ff = spawn("ffmpeg", ["-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0", "-af", filter, "-f", "s16le", "-ar", "24000", "-ac", "1", "pipe:1"]);
    const out: Buffer[] = [];
    ff.stdout.on("data", (chunk: Buffer) => out.push(chunk));
    ff.on("error", reject);
    ff.on("close", (code) => (code === 0 ? resolve(Buffer.concat(out)) : reject(new Error(`ffmpeg exited with ${code}`))));
    ff.stdin.on("error", () => undefined);
    ff.stdin.end(pcm);
  });
}
