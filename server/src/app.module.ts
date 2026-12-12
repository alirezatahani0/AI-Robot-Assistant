import { Module } from "@nestjs/common";

import { config } from "./config.js";
import { DashboardController } from "./dashboard.controller.js";
import { EventsService } from "./events.service.js";
import { EvesController } from "./eves/eves.controller.js";
import { EvesService } from "./eves/eves.service.js";
import { EveRegistry } from "./eves/registry.js";
import { VoiceStatus } from "./voice-status.js";
import { VoiceService } from "./voice.service.js";

export type AppModuleOptions = {
  registry: EveRegistry;
  voiceLoop: boolean;
};

export function createAppModule(options: AppModuleOptions) {
  @Module({
    controllers: [EvesController, DashboardController],
    providers: [
      EventsService,
      VoiceStatus,
      EvesService,
      VoiceService,
      { provide: EveRegistry, useValue: options.registry },
      { provide: "VOICE_LOOP", useValue: options.voiceLoop },
    ],
  })
  class AppModule {}

  return AppModule;
}

export async function loadDefaultRegistry(): Promise<EveRegistry> {
  const registry = new EveRegistry(config.dataDir);
  await registry.load();
  return registry;
}
