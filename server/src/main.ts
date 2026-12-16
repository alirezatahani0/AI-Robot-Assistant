import "reflect-metadata";

import { config } from "./config.js";
import { loadDefaultRegistry, pingMongo } from "./app.module.js";
import { createNestEveApp } from "./nest-app.js";

try {
  const { registry, client, instructionLog, heardLog } = await loadDefaultRegistry();
  const app = await createNestEveApp({
    registry,
    port: config.port,
    host: config.host,
    voiceLoop: config.voiceLoop,
    mongoPing: () => pingMongo(client),
    instructionLog,
    heardLog,
  });

  console.log(`EVE dashboard: http://127.0.0.1:${app.port}/dashboards/default`);
  console.log(`EVE mongo: ${config.mongoUri} db=eve collections=eves,instruction_logs,heard_logs`);
  console.log(`Robot link: ws://<this Mac>:${app.port}/robot  discovery udp ${app.discoveryPort || "off"}`);
  if (!config.robotToken) console.log("ROBOT_TOKEN is not set: the robot will be refused until you set it in .env.");
  if (!config.voiceLoop) console.log("Voice loop disabled (EVE_VOICE_LOOP=0)");
} catch (err) {
  console.error(err);
  process.exit(1);
}
