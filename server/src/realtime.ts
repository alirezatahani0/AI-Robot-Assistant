import OpenAI from "openai";
import { OpenAIRealtimeWS } from "openai/realtime/ws";

import { compileInstructions } from "./personality/compile.js";
import type { PersonalityStore } from "./personality/store.js";
import { applyMacCommand, MAC_TOOLS } from "./mac-command.js";
import { PERSONALITY_TOOLS, applyPersonalityTool } from "./personality/tools.js";
import { COACH_TOOLS, COACH_TOOL_NAMES, applyCoachTool, type CoachContext } from "./coach/tools.js";
import type { CoachStore } from "./coach/store.js";
import type { ExecutorResult } from "./executor.hub.js";
export type MicCapture = {
  start: (onPcm: (chunk: Buffer) => void) => void;
  stop: () => void;
};
import { flushAudioOnSessionUpdated, RealtimeMicPipe } from "./session-gate.js";

export type TurnPhase = "listen" | "think" | "speak" | "idle";

const SOCKET_OPEN = 1;
const SOCKET_CLOSING = 2;
const SOCKET_CLOSED = 3;

export type OpenableSocket = {
  readyState: number;
  once: (event: "open" | "close" | "error", listener: (...args: unknown[]) => void) => void;
  off?: (event: "open" | "close" | "error", listener: (...args: unknown[]) => void) => void;
};

export function waitForSocketOpen(socket: OpenableSocket, timeoutMs = 15_000): Promise<void> {
  if (socket.readyState === SOCKET_OPEN) return Promise.resolve();
  if (socket.readyState === SOCKET_CLOSING || socket.readyState === SOCKET_CLOSED) {
    return Promise.reject(new Error("Realtime socket closed before it opened"));
  }

  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      cleanup();
      reject(new Error("Timed out waiting for Realtime socket"));
    }, timeoutMs);

    const cleanup = () => {
      clearTimeout(timer);
      socket.off?.("open", onOpen);
      socket.off?.("error", onError);
      socket.off?.("close", onClose);
    };

    const onOpen = () => {
      cleanup();
      resolve();
    };
    const onError = () => {
      cleanup();
      reject(new Error("Realtime socket failed before it opened"));
    };
    const onClose = () => {
      cleanup();
      reject(new Error("Realtime socket closed before it opened"));
    };

    socket.once("open", onOpen);
    socket.once("error", onError);
    socket.once("close", onClose);
  });
}

export type RealtimeTurnResult = {
  audio: Buffer;
  transcript: string;
  skipped: boolean;
  reason?: string;
  usage?: { inputTokens: number; outputTokens: number };
};

type LiveHooks = {
  onPhase?: (phase: TurnPhase) => void;
  onInstructionsRefresh?: (refresh: (instructions: string) => void) => void;
  onInstructionsSent?: (instructions: string) => void;
};

export async function runRealtimeTurn(options: {
  apiKey: string;
  model: string;
  voice: string;
  store: PersonalityStore;
  mic: MicCapture;
  silenceMs: number;
  maxTurnSec: number;
  noSpeechSec: number;
  runMacCommand?: (command: string) => Promise<ExecutorResult>;
  coach?: CoachStore;
  coachContext?: CoachContext;
  /** Extra instructions added after the personality, for example the coach context. */
  instructionsExtra?: () => string;
  /** When set, Eve speaks this on her own: no mic, no tools, one answer. */
  spokenPrompt?: string;
  hooks?: LiveHooks;
}): Promise<RealtimeTurnResult> {
  const client = new OpenAI({ apiKey: options.apiKey });
  const rt = await OpenAIRealtimeWS.create(client, { model: options.model });
  const audioParts: Buffer[] = [];
  const transcriptParts: string[] = [];
  const announce = options.spokenPrompt !== undefined;
  let heardSpeech = announce;
  let thinking = false;
  let done = false;
  let errorMessage: string | undefined;
  let pendingTools = 0;
  let sawAudio = false;
  let responseFinished = false;
  let inputTokens = 0;
  let outputTokens = 0;
  const buildInstructions = () =>
    compileInstructions(options.store.current(), options.instructionsExtra?.() ?? "");
  const pipe = new RealtimeMicPipe((chunk) => {
    if (done) return;
    send({
      type: "input_audio_buffer.append",
      audio: chunk.toString("base64"),
    });
  });

  rt.on("error", (err) => {
    errorMessage = err.message;
  });

  // Capture immediately so BOOT speech is not lost while the socket opens.
  if (!announce) options.mic.start((chunk) => pipe.push(chunk));

  try {
    await waitForSocketOpen(rt.socket);
  } catch (err) {
    if (!announce) options.mic.stop();
    try {
      rt.close();
    } catch {
      // Socket may already be closed.
    }
    throw err;
  }

  const send = (event: Record<string, unknown>) => {
    if (done || rt.socket.readyState !== SOCKET_OPEN) return false;
    rt.send(event as never);
    return true;
  };

  const sendInstructions = (instructions: string, session: Record<string, unknown> = {}) => {
    const sent = send({
      type: "session.update",
      session: { type: "realtime", ...session, instructions },
    });
    if (sent) options.hooks?.onInstructionsSent?.(instructions);
    return sent;
  };

  const refreshInstructions = (instructions: string) => {
    sendInstructions(instructions);
  };

  options.hooks?.onInstructionsRefresh?.(refreshInstructions);

  // Hold every mic chunk, including preroll, until the session accepts our format.
  flushAudioOnSessionUpdated(rt, pipe);

  sendInstructions(buildInstructions(), {
    model: options.model,
    output_modalities: ["audio"],
    tools: announce ? [] : [...PERSONALITY_TOOLS, ...MAC_TOOLS, ...(options.coach ? COACH_TOOLS : [])],
    tool_choice: announce ? "none" : "auto",
    audio: {
      input: {
          format: { type: "audio/pcm", rate: 24000 },
          turn_detection: {
            type: "server_vad",
            create_response: true,
            interrupt_response: false,
            silence_duration_ms: options.silenceMs,
          },
        },
      output: {
        format: { type: "audio/pcm", rate: 24000 },
        voice: options.voice,
      },
    },
  });

  if (announce) {
    send({
      type: "conversation.item.create",
      item: { type: "message", role: "user", content: [{ type: "input_text", text: options.spokenPrompt }] },
    });
    send({ type: "response.create" });
  }

  const started = Date.now();
  options.hooks?.onPhase?.(announce ? "think" : "listen");
  pipe.onSocketOpen();

  await new Promise<void>((resolve) => {
    const finish = () => {
      if (done) return;
      done = true;
      if (!announce) options.mic.stop();
      try {
        rt.close();
      } catch {
        // Socket may already be closed.
      }
      resolve();
    };

    const maybeFinish = () => {
      if (!responseFinished) return;
      clearInterval(timer);
      finish();
    };

    const timer = setInterval(() => {
      const elapsed = (Date.now() - started) / 1000;
      if (!heardSpeech && elapsed >= options.noSpeechSec) {
        errorMessage = "No speech detected before timeout — touch the pad and speak.";
        finish();
      } else if (elapsed >= options.maxTurnSec + 25) {
        errorMessage = "Timed out waiting for Realtime response";
        finish();
      }
    }, 200);

    rt.on("event", (event) => {
      const type = event.type;
      if (type === "error") {
        errorMessage = event.error?.message || "Realtime error";
        clearInterval(timer);
        finish();
        return;
      }
      if (type === "input_audio_buffer.speech_started") {
        heardSpeech = true;
        return;
      }
      if (type === "input_audio_buffer.speech_stopped" || type === "response.created") {
        if (!announce) options.mic.stop();
        if (!thinking) {
          thinking = true;
          options.hooks?.onPhase?.("think");
        }
        return;
      }
      if (type === "response.output_audio.delta") {
        const delta = "delta" in event ? String(event.delta || "") : "";
        if (delta) {
          sawAudio = true;
          audioParts.push(Buffer.from(delta, "base64"));
        }
        return;
      }
      if (type === "response.output_audio_transcript.delta") {
        const delta = "delta" in event ? String(event.delta || "") : "";
        if (delta) transcriptParts.push(delta);
        return;
      }
      if (type === "response.function_call_arguments.done") {
        pendingTools += 1;
        void handleTool(event).finally(() => {
          pendingTools -= 1;
        });
        return;
      }
      if (type === "response.done") {
        const used = (event as { response?: { usage?: { input_tokens?: number; output_tokens?: number } } }).response?.usage;
        inputTokens += Number(used?.input_tokens) || 0;
        outputTokens += Number(used?.output_tokens) || 0;
        if (pendingTools > 0) return;
        if (!sawAudio && pendingTools === 0) {
          // Tool-only response: wait for the follow-up spoken confirmation.
          const status = event.response?.status;
          const output = event.response?.output ?? [];
          const hadCall = output.some((item) => item.type === "function_call");
          if (hadCall) return;
          if (status && status !== "completed") {
            errorMessage = `Realtime response status=${status}`;
          }
        }
        responseFinished = true;
        maybeFinish();
      }
    });

    rt.on("error", (err) => {
      errorMessage = err.message;
      clearInterval(timer);
      finish();
    });
  });

  options.hooks?.onInstructionsRefresh?.(() => undefined);

  const audio = Buffer.concat(audioParts);
  if (!audio.length) {
    return {
      audio,
      transcript: transcriptParts.join(""),
      skipped: true,
      reason: errorMessage || "No speech detected before timeout — touch the pad and speak.",
      usage: { inputTokens, outputTokens },
    };
  }
  return {
    audio,
    transcript: transcriptParts.join("").trim(),
    skipped: false,
    reason: errorMessage,
    usage: { inputTokens, outputTokens },
  };

  async function handleTool(event: {
    name?: string;
    call_id?: string;
    arguments?: string;
  }): Promise<void> {
    const name = String(event.name || "");
    const callId = String(event.call_id || "");
    let args: Record<string, unknown> = {};
    try {
      args = JSON.parse(event.arguments || "{}") as Record<string, unknown>;
    } catch {
      args = {};
    }
    const isCoach = COACH_TOOL_NAMES.has(name) && options.coach !== undefined;
    const result =
      name === "run_mac_command"
        ? await applyMacCommand(args.command, options.runMacCommand, args.confirmed === true)
        : isCoach
          ? await applyCoachTool(options.coach!, name, args, {
              personality: options.store,
              ...(options.coachContext ?? {}),
            })
          : await applyPersonalityTool(options.store, name, args);
    send({
      type: "conversation.item.create",
      item: {
        type: "function_call_output",
        call_id: callId,
        output: JSON.stringify(result),
      },
    });
    if (name !== "run_mac_command") {
      refreshInstructions(buildInstructions());
    }
    send({ type: "response.create" });
  }
}
