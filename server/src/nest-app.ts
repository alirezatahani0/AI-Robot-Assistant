import "reflect-metadata";

import { NestFactory } from "@nestjs/core";
import type { NestExpressApplication } from "@nestjs/platform-express";

import { createAppModule } from "./app.module.js";
import type { EveRegistry } from "./eves/registry.js";
import type { HeardLog } from "./heard-log.js";
import type { InstructionLog } from "./instruction-log.js";

export type NestEveApp = {
  port: number;
  close: () => Promise<void>;
};

export async function createNestEveApp(options: {
  registry: EveRegistry;
  port: number;
  host?: string;
  voiceLoop: boolean;
  mongoPing?: () => Promise<boolean>;
  instructionLog?: InstructionLog;
  heardLog?: HeardLog;
}): Promise<NestEveApp> {
  const app = await NestFactory.create<NestExpressApplication>(
    createAppModule({
      registry: options.registry,
      voiceLoop: options.voiceLoop,
      mongoPing: options.mongoPing,
      instructionLog: options.instructionLog,
      heardLog: options.heardLog,
    }),
    { logger: ["error", "warn"], abortOnError: false },
  );
  await app.listen(options.port, options.host ?? "127.0.0.1");
  const address = app.getHttpServer().address();
  const port = typeof address === "object" && address ? address.port : options.port;
  return {
    port,
    close: async () => {
      await app.close();
    },
  };
}
