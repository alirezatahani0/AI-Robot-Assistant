export class VoiceStatus {
  voice = "idle";

  set(voice: string): void {
    this.voice = voice;
  }

  get(): { voice: string } {
    return { voice: this.voice };
  }
}
