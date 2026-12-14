import { config } from "./config.js";
import type { EventsService } from "./events.service.js";
import { EspClient } from "./esp.js";
import { EspMic } from "./esp-mic.js";
import type { PersonalityStore } from "./personality/store.js";
import { compileInstructions } from "./personality/compile.js";
import { InstructionLog } from "./instruction-log.js";
import type { ExecutorResult } from "./executor.hub.js";
import { runRealtimeTurn, type TurnPhase } from "./realtime.js";

export type VoiceRuntime = {
  status: () => { voice: string };
  stop: () => void;
};

export function startVoiceLoop(
  store: PersonalityStore,
  server: EventsService,
  onVoice?: (voice: string) => void,
  instructionLog?: InstructionLog,
  runMacCommand?: (command: string) => Promise<ExecutorResult>,
): VoiceRuntime {
  let voice = "idle";
  let stopped = false;
  let refreshLive: ((instructions: string) => void) | null = null;

  store.onChange((profile) => {
    refreshLive?.(compileInstructions(profile));
    server.broadcast({ eveId: "default", personality: profile, voice });
  });

  const setVoice = (next: string) => {
    voice = next;
    onVoice?.(next);
    server.broadcast({ eveId: "default", personality: store.current(), voice });
  };

  const esp = new EspClient(config.espHost, config.espPlayPort, config.espGain);
  const mic = new EspMic(config.espHost, config.espMicPort);

  const loop = async () => {
    if (!config.openaiKey) {
      setVoice("needs OPENAI_API_KEY");
      return;
    }
    console.log(`Voice loop: ESP ${config.espHost}  model=${config.model}`);
    while (!stopped) {
      try {
        setVoice("waiting for touch");
        await esp.waitForBoot();
        if (stopped) break;
        console.log("Touch detected — opening Realtime");
        setVoice("listen");
        await safeFace(esp, "listen");
        // runRealtimeTurn holds mic audio until session.updated, then flushes it.
        const result = await runRealtimeTurn({
          apiKey: config.openaiKey,
          model: config.model,
          voice: config.voice,
          store,
          mic,
          silenceMs: config.silenceMs,
          maxTurnSec: config.maxTurnSec,
          noSpeechSec: config.noSpeechSec,
          runMacCommand,
          hooks: {
            onPhase: (phase: TurnPhase) => {
              setVoice(phase);
              void safeFace(esp, phase === "speak" ? "speak" : phase);
            },
            onInstructionsRefresh: (refresh) => {
              refreshLive = refresh;
            },
            onInstructionsSent: (instructions) => {
              void instructionLog
                ?.record("default", instructions)
                .then((entry) => {
                  server.broadcast({ eveId: "default", instructionLog: entry });
                })
                .catch((err) => {
                  console.error(`Instruction log save failed: ${String(err)}`);
                });
            },
          },
        });
        refreshLive = null;
        if (result.skipped) {
          console.log(`Turn skipped: ${result.reason}`);
          setVoice("idle");
          await safeFace(esp, "idle");
          continue;
        }
        setVoice("speak");
        await safeFace(esp, "speak");
        await esp.playPcm24(result.audio);
        if (result.transcript) console.log(`EVE: ${result.transcript}`);
        setVoice("idle");
        await safeFace(esp, "idle");
      } catch (err) {
        refreshLive = null;
        mic.stop();
        console.error(`Voice loop error: ${String(err)}`);
        setVoice("error");
        await safeFace(esp, "idle");
        await sleep(1000);
      }
    }
  };

  void loop();

  return {
    status: () => ({ voice }),
    stop: () => {
      stopped = true;
      mic.stop();
    },
  };
}

async function safeFace(esp: EspClient, state: string): Promise<void> {
  try {
    await esp.setFace(state);
  } catch (err) {
    console.error(`Face ${state} skipped: ${String(err)}`);
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
