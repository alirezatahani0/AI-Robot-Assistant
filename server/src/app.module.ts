import { Module } from "@nestjs/common";
import type { MongoClient } from "mongodb";

import { config } from "./config.js";
import { DashboardController } from "./dashboard.controller.js";
import { EventsService } from "./events.service.js";
import { EvesController } from "./eves/eves.controller.js";
import { EvesService } from "./eves/eves.service.js";
import { EveRegistry } from "./eves/registry.js";
import { connectMongo, eveCollection, pingMongo } from "./mongo.js";
import { MongoEveRepository } from "./personality/repository.js";
import { VoiceStatus } from "./voice-status.js";
import { VoiceService } from "./voice.service.js";

export type AppModuleOptions = {
  registry: EveRegistry;
  voiceLoop: boolean;
  mongoPing?: () => Promise<boolean>;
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
      { provide: "MONGO_PING", useValue: options.mongoPing ?? (async () => true) },
    ],
  })
  class AppModule {}

  return AppModule;
}

export async function loadDefaultRegistry(): Promise<{ registry: EveRegistry; client: MongoClient }> {
  const client = await connectMongo(config.mongoUri);
  const registry = new EveRegistry(new MongoEveRepository(eveCollection(client)), config.dataDir);
  await registry.load();
  return { registry, client };
}

export { pingMongo };
