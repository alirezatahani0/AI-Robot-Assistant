import type { PersonalityStore } from "../personality/store.js";
import { listModes, listPacks, findPack, findMode } from "./modes.js";
import { CoachStore, cleanText, type ScoreKind } from "./store.js";

export type CoachContext = {
  personality?: PersonalityStore;
  robot?: { getGain(): number; setGain(gain: number): void };
  pricePerMillionIn?: number;
  pricePerMillionOut?: number;
};

const obj = (properties: Record<string, unknown>, required: string[] = []) => ({
  type: "object",
  properties,
  required,
});

export const COACH_TOOLS = [
  {
    type: "function" as const,
    name: "set_mode",
    description: "Switch Eve's mode (for example objection_dojo, negotiation, breathing). Use normal to go back.",
    parameters: obj({ mode: { type: "string", description: "A mode id or name." } }, ["mode"]),
  },
  {
    type: "function" as const,
    name: "list_modes",
    description: "List the modes and personality packs Eve can switch to.",
    parameters: obj({}),
  },
  {
    type: "function" as const,
    name: "mode_state",
    description: "Save a short note about where the current mode game or exercise has got to (round, score, persona). Empty text clears it.",
    parameters: obj({ text: { type: "string" } }, ["text"]),
  },
  {
    type: "function" as const,
    name: "apply_pack",
    description: "Apply a personality pack (coach, hype, deadpan, zen) that sets all personality traits at once.",
    parameters: obj({ pack: { type: "string" } }, ["pack"]),
  },
  {
    type: "function" as const,
    name: "memory",
    description: "Remember, forget, or list short facts about the user.",
    parameters: obj(
      { action: { type: "string", enum: ["remember", "forget", "list"] }, text: { type: "string" } },
      ["action"],
    ),
  },
  {
    type: "function" as const,
    name: "crm",
    description: "Voice CRM notebook. Log a note about an account, or list recent notes (optionally for one account).",
    parameters: obj(
      { action: { type: "string", enum: ["log", "list"] }, account: { type: "string" }, note: { type: "string" } },
      ["action"],
    ),
  },
  {
    type: "function" as const,
    name: "battle_card",
    description: "Save, get, or list short battle cards: what to say against a competitor.",
    parameters: obj(
      {
        action: { type: "string", enum: ["save", "get", "list"] },
        competitor: { type: "string" },
        text: { type: "string" },
      },
      ["action"],
    ),
  },
  {
    type: "function" as const,
    name: "score",
    description: "Add XP for a win, a closed deal, a rejection, or plain xp, or show the scoreboard.",
    parameters: obj(
      {
        action: { type: "string", enum: ["add", "show"] },
        kind: { type: "string", enum: ["win", "rejection", "deal", "xp"] },
        amount: { type: "number", description: "Only for kind xp, 0 to 500." },
        reason: { type: "string" },
      },
      ["action"],
    ),
  },
  {
    type: "function" as const,
    name: "pipeline",
    description: "Track deals. update sets a deal's stage (and value), list shows open deals (or a stage such as lost), stale shows deals not touched for a week.",
    parameters: obj(
      {
        action: { type: "string", enum: ["update", "list", "stale"] },
        deal: { type: "string" },
        stage: { type: "string" },
        value: { type: "number" },
      },
      ["action"],
    ),
  },
  {
    type: "function" as const,
    name: "anniversary",
    description: "Customer anniversaries. add saves a customer and a date (MM-DD or YYYY-MM-DD), list shows all, due shows the ones in the next 7 days.",
    parameters: obj(
      {
        action: { type: "string", enum: ["add", "list", "due"] },
        customer: { type: "string" },
        date: { type: "string" },
        note: { type: "string" },
      },
      ["action"],
    ),
  },
  {
    type: "function" as const,
    name: "set_speaker_volume",
    description: "Change how loud Eve's voice is on the robot speaker. Give direction up or down, or a level from 1 to 10.",
    parameters: obj({ direction: { type: "string", enum: ["up", "down"] }, level: { type: "number" } }),
  },
  {
    type: "function" as const,
    name: "alerts",
    description:
      "Turn Eve's own announcements on or off. meetings: a spoken heads-up before a calendar meeting. proactive: unprompted nudges (stale deals, anniversaries, hype). Pass only the ones that change. Call with no arguments to hear the current state.",
    parameters: obj({ meetings: { type: "boolean" }, proactive: { type: "boolean" } }),
  },
  {
    type: "function" as const,
    name: "usage",
    description: "Say how many turns and tokens Eve has used today and in total.",
    parameters: obj({}),
  },
];

export const COACH_TOOL_NAMES = new Set(COACH_TOOLS.map((tool) => tool.name));

export const GAIN_MIN = 0.8;
export const GAIN_MAX = 3.5;
const GAIN_STEP = 0.3;

function levelToGain(level: number): number {
  const clamped = Math.max(1, Math.min(10, level));
  return Math.round((GAIN_MIN + ((clamped - 1) / 9) * (GAIN_MAX - GAIN_MIN)) * 10) / 10;
}

function gainToLevel(gain: number): number {
  return Math.round(1 + ((gain - GAIN_MIN) / (GAIN_MAX - GAIN_MIN)) * 9);
}

type Result = Record<string, unknown> & { ok: boolean };

const fail = (error: string): Result => ({ ok: false, error });

const KINDS: ScoreKind[] = ["win", "rejection", "deal", "xp"];

export async function applyCoachTool(
  coach: CoachStore,
  name: string,
  args: Record<string, unknown>,
  context: CoachContext = {},
): Promise<Result> {
  const action = typeof args.action === "string" ? args.action : "";
  switch (name) {
    case "set_mode": {
      const mode = coach.setMode(args.mode);
      return mode ? { ok: true, mode: mode.id, name: mode.name } : fail("unknown mode. Call list_modes");
    }
    case "list_modes":
      return {
        ok: true,
        current: coach.currentMode().id,
        modes: listModes().map((mode) => ({ id: mode.id, name: mode.name, summary: mode.summary })),
        packs: listPacks().map((pack) => ({ id: pack.id, name: pack.name, summary: pack.summary })),
      };
    case "mode_state":
      return { ok: true, state: coach.setModeState(args.text) };
    case "apply_pack": {
      const pack = findPack(args.pack);
      if (!pack) return fail("unknown pack. Try coach, hype, deadpan, or zen");
      if (!context.personality) return fail("personality is not available");
      await context.personality.updateTraits(pack.traits);
      return { ok: true, pack: pack.id, name: pack.name };
    }
    case "memory": {
      if (action === "remember") {
        const saved = coach.remember(args.text);
        return saved ? { ok: true, remembered: saved.text } : fail("nothing to remember");
      }
      if (action === "forget") {
        const removed = coach.forget(args.text);
        return removed ? { ok: true, forgotten: removed } : fail("nothing matched");
      }
      if (action === "list") return { ok: true, memories: coach.memories() };
      return fail("action must be remember, forget, or list");
    }
    case "crm": {
      if (action === "log") {
        const saved = coach.crmLog(args.account, args.note);
        return saved ? { ok: true, logged: saved } : fail("an account and a note are needed");
      }
      if (action === "list") {
        const rows = coach.crmList(args.account).map((row) => ({ account: row.account, note: row.note, on: row.at.slice(0, 10) }));
        return { ok: true, notes: rows };
      }
      return fail("action must be log or list");
    }
    case "battle_card": {
      if (action === "save") {
        const saved = coach.cardSave(args.competitor, args.text);
        return saved ? { ok: true, saved: saved.competitor } : fail("a competitor and text are needed, or the cards are full");
      }
      if (action === "get") {
        const text = coach.cardGet(args.competitor);
        return text ? { ok: true, card: text } : { ok: false, error: "no card for that competitor", have: coach.cardNames() };
      }
      if (action === "list") return { ok: true, competitors: coach.cardNames() };
      return fail("action must be save, get, or list");
    }
    case "score": {
      if (action === "show") return { ok: true, ...coach.scoreSummary() };
      if (action === "add") {
        const kind = typeof args.kind === "string" ? (args.kind as ScoreKind) : "xp";
        if (!KINDS.includes(kind)) return fail("kind must be win, rejection, deal, or xp");
        const result = coach.scoreAdd(kind, args.amount, args.reason);
        return { ok: true, ...result };
      }
      return fail("action must be add or show");
    }
    case "pipeline": {
      if (action === "update") {
        const row = coach.pipelineUpdate(args.deal, args.stage, args.value);
        return row ? { ok: true, deal: row.deal, stage: row.stage, value: row.value } : fail("a deal and a stage are needed");
      }
      if (action === "list") return { ok: true, deals: coach.pipelineList(args.stage).slice(0, 12) };
      if (action === "stale") return { ok: true, stale: coach.pipelineStale(7).slice(0, 12) };
      return fail("action must be update, list, or stale");
    }
    case "anniversary": {
      if (action === "add") {
        const row = coach.anniversaryAdd(args.customer, args.date, args.note);
        return row ? { ok: true, saved: row } : fail("a customer and a date like 03-14 are needed");
      }
      if (action === "list") return { ok: true, anniversaries: coach.anniversaries() };
      if (action === "due") return { ok: true, due: coach.anniversariesDue(7) };
      return fail("action must be add, list, or due");
    }
    case "set_speaker_volume": {
      const robot = context.robot;
      if (!robot) return fail("the robot speaker is not available");
      const current = robot.getGain();
      let next = current;
      const level = Number(args.level);
      if (args.direction === "up") next = current + GAIN_STEP;
      else if (args.direction === "down") next = current - GAIN_STEP;
      else if (Number.isFinite(level)) next = levelToGain(level);
      else return fail("give a direction up or down, or a level from 1 to 10");
      next = Math.round(Math.max(GAIN_MIN, Math.min(GAIN_MAX, next)) * 10) / 10;
      robot.setGain(next);
      coach.setGain(next);
      return { ok: true, volumeLevel: gainToLevel(next), atLimit: next === GAIN_MAX || next === GAIN_MIN };
    }
    case "alerts": {
      if (typeof args.meetings === "boolean") coach.setMeetings(args.meetings);
      if (typeof args.proactive === "boolean") coach.setProactive(args.proactive);
      return { ok: true, meetings: coach.meetingsOn(), proactive: coach.proactive() };
    }
    case "usage": {
      const summary = coach.usageSummary(context.pricePerMillionIn ?? 0, context.pricePerMillionOut ?? 0);
      return { ok: true, ...summary };
    }
    default:
      return fail(`unknown tool ${name}`);
  }
}

export { cleanText, findMode };
