import "reflect-metadata";

import { NestFactory } from "@nestjs/core";
import type { NestExpressApplication } from "@nestjs/platform-express";

import { createAppModule } from "./app.module.js";
import { ExecutorHub } from "./executor.hub.js";
import { createExecutorTlsServer } from "./executor.tls.js";
import type { EveRegistry } from "./eves/registry.js";
import type { HeardLog } from "./heard-log.js";
import type { InstructionLog } from "./instruction-log.js";
import { config } from "./config.js";
import { RobotDiscovery } from "./robot-discovery.js";
import { RobotHub } from "./robot-hub.js";

export type NestEveApp = {
  port: number;
  executorPort: number;
  discoveryPort: number;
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
  robotHub?: RobotHub;
}): Promise<NestEveApp> {
  const app = await NestFactory.create<NestExpressApplication>(
    createAppModule({
      registry: options.registry,
      voiceLoop: options.voiceLoop,
      mongoPing: options.mongoPing,
      instructionLog: options.instructionLog,
      heardLog: options.heardLog,
      robotHub: options.robotHub,
    }),
    { logger: ["error", "warn"], abortOnError: false },
  );
  await app.listen(options.port, options.host ?? "127.0.0.1");
  const hub = app.get(ExecutorHub);
  const tlsServer = createExecutorTlsServer();
  const tlsPort = options.port === 0 ? 0 : Number(process.env.EVE_EXECUTOR_TLS_PORT || 8788);
  await new Promise<void>((resolve, reject) => {
    tlsServer.once("error", reject);
    tlsServer.listen(tlsPort, options.host ?? "127.0.0.1", () => resolve());
  });
  hub.attach(tlsServer);
  const address = app.getHttpServer().address();
  const port = typeof address === "object" && address ? address.port : options.port;
  const tlsAddress = tlsServer.address();
  const executorPort = typeof tlsAddress === "object" && tlsAddress ? tlsAddress.port : tlsPort;

  const robotHub = app.get(RobotHub);
  robotHub.attach(app.getHttpServer());
  const discovery = new RobotDiscovery();
  let discoveryPort = 0;
  try {
    discoveryPort = await discovery.start(options.port === 0 ? 0 : config.robotDiscoveryPort, port);
  } catch (err) {
    console.error(`Robot discovery is off: ${String(err)}`);
  }
  return {
    port,
    executorPort,
    discoveryPort,
    close: async () => {
      hub.close();
      robotHub.close();
      await discovery.close();
      await new Promise<void>((resolve) => tlsServer.close(() => resolve()));
      await app.close();
    },
  };
}
