import { Inject, Injectable, type OnModuleDestroy, type OnModuleInit } from "@nestjs/common";

import { config } from "./config.js";
import { EventsService } from "./events.service.js";
import { EvesService } from "./eves/eves.service.js";
import { ExecutorHub } from "./executor.hub.js";
import { InstructionLog } from "./instruction-log.js";
import { RobotHub } from "./robot-hub.js";
import { PhraseLibrary } from "./phrases/library.js";
import { VoiceStatus } from "./voice-status.js";
import { startVoiceLoop, type VoiceRuntime } from "./voice.js";

@Injectable()
export class VoiceService implements OnModuleInit, OnModuleDestroy {
  private runtime: VoiceRuntime | null = null;
  private voice = "idle";

  constructor(
    @Inject(EvesService) private readonly eves: EvesService,
    @Inject(EventsService) private readonly events: EventsService,
    @Inject("VOICE_LOOP") private readonly enabled: boolean,
    @Inject(VoiceStatus) private readonly voiceStatus: VoiceStatus,
    @Inject(InstructionLog) private readonly instructionLog: InstructionLog,
    @Inject(ExecutorHub) private readonly executor: ExecutorHub,
    @Inject(RobotHub) private readonly robot: RobotHub,
  ) {}

  status() {
    return this.voiceStatus.get();
  }

  async onModuleInit() {
    if (!this.enabled) {
      this.voiceStatus.set("idle");
      return;
    }
    const eve = this.eves.defaultEve();
    const store = eve.store;
    this.runtime = startVoiceLoop(
      store,
      this.events,
      this.robot,
      (voice) => this.voiceStatus.set(voice),
      this.instructionLog,
      (command) => this.executor.run(command),
      { coach: eve.coach, phrases: await PhraseLibrary.load(config.phrasesDir) },
    );
  }

  onModuleDestroy() {
    this.runtime?.stop();
  }
}
