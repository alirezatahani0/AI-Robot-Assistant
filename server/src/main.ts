import "reflect-metadata";

import { config } from "./config.js";
import { loadDefaultRegistry } from "./app.module.js";
import { createNestEveApp } from "./nest-app.js";

const registry = await loadDefaultRegistry();
const app = await createNestEveApp({
  registry,
  port: config.port,
  host: config.host,
  voiceLoop: config.voiceLoop,
});

console.log(`EVE dashboard: http://127.0.0.1:${app.port}/dashboards/default`);
console.log(`EVE data: ${config.dataDir}`);
console.log(`ESP host: ${config.espHost}`);
if (!config.voiceLoop) console.log("Voice loop disabled (EVE_VOICE_LOOP=0)");
