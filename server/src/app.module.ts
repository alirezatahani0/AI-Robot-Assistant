import { Module } from "@nestjs/common";
import type { MongoClient } from "mongodb";

import { CoachController } from "./coach/coach.controller.js";
import { config } from "./config.js";
import { DashboardController } from "./dashboard.controller.js";
import { EventsService } from "./events.service.js";
import { ExecutorController } from "./executor.controller.js";
import { ExecutorHub } from "./executor.hub.js";
import { EvesController } from "./eves/eves.controller.js";
import { EvesService } from "./eves/eves.service.js";
import { EveRegistry } from "./eves/registry.js";
import { HeardLog } from "./heard-log.js";
import { InstructionLog } from "./instruction-log.js";
import { MongoHeardLogRepository, MongoInstructionLogRepository } from "./log-repository.js";
import { connectMongo, eveCollection, heardLogCollection, instructionLogCollection, pingMongo } from "./mongo.js";
import { MongoEveRepository } from "./personality/repository.js";
import { RobotHub } from "./robot-hub.js";
import { VoiceStatus } from "./voice-status.js";
import { VoiceService } from "./voice.service.js";

export type AppModuleOptions = {
  registry: EveRegistry;
  voiceLoop: boolean;
  mongoPing?: () => Promise<boolean>;
  instructionLog?: InstructionLog;
  heardLog?: HeardLog;
  robotHub?: RobotHub;
};

export function createAppModule(options: AppModuleOptions) {
  @Module({
    controllers: [EvesController, DashboardController, ExecutorController, CoachController],
    providers: [
      EventsService,
      ExecutorHub,
      VoiceStatus,
      EvesService,
      VoiceService,
      { provide: RobotHub, useValue: options.robotHub ?? new RobotHub() },
      { provide: EveRegistry, useValue: options.registry },
      { provide: "VOICE_LOOP", useValue: options.voiceLoop },
      { provide: "MONGO_PING", useValue: options.mongoPing ?? (async () => true) },
      { provide: InstructionLog, useValue: options.instructionLog ?? new InstructionLog() },
      { provide: HeardLog, useValue: options.heardLog ?? new HeardLog() },
    ],
  })
  class AppModule {}

  return AppModule;
}

export async function loadDefaultRegistry(): Promise<{
  registry: EveRegistry;
  client: MongoClient;
  instructionLog: InstructionLog;
  heardLog: HeardLog;
}> {
  const client = await connectMongo(config.mongoUri);
  const registry = new EveRegistry(new MongoEveRepository(eveCollection(client)), config.dataDir);
  await registry.load();
  const instructionLog = new InstructionLog(20, new MongoInstructionLogRepository(instructionLogCollection(client)));
  const heardLog = new HeardLog(20, new MongoHeardLogRepository(heardLogCollection(client)));
  for (const eve of registry.list()) {
    await instructionLog.load(eve.id);
    await heardLog.load(eve.id);
  }
  return { registry, client, instructionLog, heardLog };
}

export { pingMongo };
