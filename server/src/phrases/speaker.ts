import type { Category } from "./catalog.js";
import type { PhraseLibrary } from "./library.js";

type Speaker = { connected(): boolean; playPcm24(pcm: Buffer): Promise<void> };

/** Picks the error line that fits a failure message. */
export function errorCategory(message: string): Category {
  const text = message.toLowerCase();
  if (text.startsWith("no speech")) return "didnt_hear";
  if (/enotfound|econnrefused|econnreset|etimedout|eai_again|fetch failed|network|socket hang up/.test(text)) {
    return "error_no_internet";
  }
  if (/realtime|openai|api key|unauthorized|rate limit|\b(401|403|429|5\d\d)\b|timed out waiting/.test(text)) {
    return "error_api";
  }
  return "error_generic";
}

/** Plays stored voice clips on the robot. It never throws: a missing clip or a dead link is just skipped. */
export class PhraseSpeaker {
  constructor(
    private readonly library: PhraseLibrary,
    private readonly robot: Speaker,
    private readonly log: (line: string) => void = console.error,
  ) {}

  /** Says a line and waits until it has finished. `sample` is text whose language decides en or fa. */
  async say(category: Category, sample?: string | null): Promise<void> {
    const play = this.begin(category, sample);
    if (play) await play;
  }

  /** Starts a line and returns the playback, or null when there is nothing to play. */
  begin(category: Category, sample?: string | null): Promise<void> | null {
    if (!this.robot.connected()) return null;
    const phrase = this.library.pickFor(category, sample);
    if (!phrase) return null;
    return this.robot.playPcm24(phrase.pcm).catch((err) => {
      this.log(`Phrase ${phrase.id} skipped: ${String(err)}`);
    });
  }
}
