import { config } from "./config.js";
import type { EventsService } from "./events.service.js";
import type { PersonalityStore } from "./personality/store.js";
import { compileInstructions } from "./personality/compile.js";
import { InstructionLog } from "./instruction-log.js";
import type { ExecutorResult } from "./executor.hub.js";
import { runRealtimeTurn, type TurnPhase } from "./realtime.js";
import type { RobotHub } from "./robot-hub.js";
import { compileCoachContext } from "./coach/context.js";
import { soundPcm24 } from "./coach/sounds.js";
import type { CoachStore } from "./coach/store.js";
import type { PhraseLibrary } from "./phrases/library.js";
import { PhraseSpeaker, errorCategory } from "./phrases/speaker.js";
import { Announcer, startProactive, type Announcement } from "./coach/proactive.js";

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
  extras: { coach?: CoachStore; phrases?: PhraseLibrary } = {},
): VoiceRuntime {
  const coach = extras.coach;
  const coachText = () => (coach ? compileCoachContext(coach, new Date()) : "");
  const saved = coach?.savedGain();
  if (saved) robot.setGain(saved);

  const announcer = new Announcer();
  const proactive = coach ? startProactive({ coach, announcer, runCommand: runMacCommand }) : null;

  const speaker = extras.phrases?.size() ? new PhraseSpeaker(extras.phrases, robot) : null;
  const lastLanguageSample = () => coach?.snapshot().lastReply ?? null;
  let voice = "idle";
  let stopped = false;
  let everConnected = false;
  robot.onConnected(() => {
    const first = !everConnected;
    everConnected = true;
    // Give the robot a moment to finish its own start-up before it hears anything.
    setTimeout(() => {
      if (stopped || !speaker || (voice !== "waiting for touch" && voice !== "idle")) return;
      void speaker.say(first ? "welcome" : "connected", lastLanguageSample());
    }, 1500);
  });
  let refreshLive: ((instructions: string) => void) | null = null;

  store.onChange((profile) => {
    refreshLive?.(compileInstructions(profile, coachText()));
    server.broadcast({ eveId: "default", personality: profile, voice });
  });

  const setVoice = (next: string) => {
    voice = next;
    onVoice?.(next);
    server.broadcast({ eveId: "default", personality: store.current(), voice });
  };

  const mic = robot.mic;

  const speakAnnouncement = async (item: Announcement) => {
    if (!robot.connected()) return;
    console.log(`Announcement: ${item.key}`);
    if (item.sound) await playSound(robot, item.sound);
    const result = await runRealtimeTurn({
      apiKey: config.openaiKey,
      model: config.model,
      voice: config.voice,
      store,
      mic,
      silenceMs: config.silenceMs,
      maxTurnSec: config.maxTurnSec,
      noSpeechSec: config.noSpeechSec,
      coach,
      instructionsExtra: coachText,
      spokenPrompt: item.prompt,
      hooks: {
        onPhase: (phase: TurnPhase) => {
          setVoice(phase);
          void safeFace(robot, phase === "speak" ? "speak" : phase);
        },
      },
    });
    if (coach && result.usage && (result.usage.inputTokens || result.usage.outputTokens)) {
      coach.recordUsage(result.usage.inputTokens, result.usage.outputTokens);
    }
    if (!result.skipped) {
      setVoice("speak");
      await safeFace(robot, "speak");
      await robot.playPcm24(result.audio);
      if (result.transcript) console.log(`EVE (announcement): ${result.transcript}`);
      coach?.recordReply(result.transcript);
    }
    setVoice("idle");
    await safeFace(robot, "idle");
  };

  const loop = async () => {
    if (!config.openaiKey) {
      setVoice("needs OPENAI_API_KEY");
      return;
    }
    console.log(`Voice loop: waiting for the robot to connect  model=${config.model}`);
    while (!stopped) {
      try {
        setVoice("waiting for touch");
        const touch = robot.waitForTouchCancelable();
        const spoken = announcer.wait();
        let touched = false;
        void touch.promise.then(() => {
          touched = true;
        });
        const winner = await Promise.race([touch.promise.then(() => null), spoken.promise]);
        touch.cancel();
        spoken.cancel();
        if (stopped) break;
        if (winner && touched) {
          announcer.unshift(winner);
        } else if (winner) {
          await speakAnnouncement(winner);
          continue;
        }
        console.log("Touch detected — opening Realtime");
        let filler: Promise<void> | null = null;
        const firstToday = coach?.beginTurn() ?? false;
        setVoice("listen");
        await safeFace(robot, "listen");
        if (firstToday) await playSound(robot, "theme");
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
          coach,
          coachContext: {
            robot,
            pricePerMillionIn: config.priceInPerMillion,
            pricePerMillionOut: config.priceOutPerMillion,
          },
          instructionsExtra: coachText,
          hooks: {
            onPhase: (phase: TurnPhase) => {
              setVoice(phase);
              void safeFace(robot, phase === "speak" ? "speak" : phase);
              if (phase === "think" && !filler && speaker && config.fillers) {
                filler = speaker.begin("thinking", lastLanguageSample());
              }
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
        if (filler) await filler;
        if (coach && result.usage && (result.usage.inputTokens || result.usage.outputTokens)) {
          coach.recordUsage(result.usage.inputTokens, result.usage.outputTokens);
        }
        if (result.skipped) {
          console.log(`Turn skipped: ${result.reason}`);
          await speaker?.say(errorCategory(result.reason ?? ""), lastLanguageSample());
          setVoice("idle");
          await safeFace(robot, "idle");
          continue;
        }
        setVoice("speak");
        await safeFace(robot, "speak");
        await robot.playPcm24(result.audio);
        if (result.transcript) console.log(`EVE: ${result.transcript}`);
        if (coach) {
          coach.recordReply(result.transcript);
          for (const name of coach.takeSounds()) await playSound(robot, name);
        }
        setVoice("idle");
        await safeFace(robot, "idle");
      } catch (err) {
        refreshLive = null;
        mic.stop();
        console.error(`Voice loop error: ${String(err)}`);
        setVoice("error");
        await speaker?.say(errorCategory(String(err)), lastLanguageSample());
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
      proactive?.stop();
      mic.stop();
    },
  };
}

async function playSound(robot: RobotHub, name: string): Promise<void> {
  const pcm = soundPcm24(name);
  if (!pcm) return;
  try {
    await robot.playPcm24(pcm);
  } catch (err) {
    console.error(`Sound ${name} skipped: ${String(err)}`);
  }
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
