import { config } from "./config.js";
import type { EventsService } from "./events.service.js";
import type { PersonalityStore } from "./personality/store.js";
import { compileInstructions } from "./personality/compile.js";
import { InstructionLog } from "./instruction-log.js";
import type { ExecutorResult } from "./executor.hub.js";
import { runRealtimeTurn, type TurnPhase } from "./realtime.js";
import type { RobotHub } from "./robot-hub.js";

export type VoiceRuntime = {
  status: () => { voice: string };
  stop: () => void;
};

export function startVoiceLoop(
  store: PersonalityStore,
  server: EventsService,
  robot: RobotHub,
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

  const mic = robot.mic;

  const loop = async () => {
    if (!config.openaiKey) {
      setVoice("needs OPENAI_API_KEY");
      return;
    }
    console.log(`Voice loop: waiting for the robot to connect  model=${config.model}`);
    while (!stopped) {
      try {
        setVoice("waiting for touch");
        await robot.waitForTouch();
        if (stopped) break;
        console.log("Touch detected — opening Realtime");
        setVoice("listen");
        await safeFace(robot, "listen");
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
              void safeFace(robot, phase === "speak" ? "speak" : phase);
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
          await safeFace(robot, "idle");
          continue;
        }
        setVoice("speak");
        await safeFace(robot, "speak");
        await robot.playPcm24(result.audio);
        if (result.transcript) console.log(`EVE: ${result.transcript}`);
        setVoice("idle");
        await safeFace(robot, "idle");
      } catch (err) {
        refreshLive = null;
        mic.stop();
        console.error(`Voice loop error: ${String(err)}`);
        setVoice("error");
        await safeFace(robot, "idle");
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

async function safeFace(robot: RobotHub, state: string): Promise<void> {
  try {
    await robot.setFace(state);
  } catch (err) {
    console.error(`Face ${state} skipped: ${String(err)}`);
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
