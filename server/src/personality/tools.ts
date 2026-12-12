import { TRAIT_ALIASES } from "./defaults.js";
import { PersonalityStore, isTraitKey } from "./store.js";
import { TRAIT_KEYS, type PersonalityProfile, type TraitKey } from "./types.js";

export type ToolResult = {
  ok: boolean;
  error?: string;
  profile: PersonalityProfile;
};

export const PERSONALITY_TOOLS = [
  {
    type: "function" as const,
    name: "set_trait",
    description: "Set one EVE personality trait to a percent from 0 to 100.",
    parameters: {
      type: "object",
      properties: {
        trait: {
          type: "string",
          description: "Trait name such as humor, directness, warmth, formality, energy, patience, curiosity, rudenessSensitivity.",
        },
        value: {
          type: "number",
          description: "Percent from 0 to 100.",
        },
      },
      required: ["trait", "value"],
    },
  },
  {
    type: "function" as const,
    name: "nudge_trait",
    description: "Raise or lower one EVE personality trait by a delta.",
    parameters: {
      type: "object",
      properties: {
        trait: { type: "string" },
        delta: { type: "number", description: "Change amount, for example 10 or -15." },
      },
      required: ["trait", "delta"],
    },
  },
  {
    type: "function" as const,
    name: "get_profile",
    description: "Read EVE's current name and personality traits.",
    parameters: { type: "object", properties: {} },
  },
  {
    type: "function" as const,
    name: "reset_profile",
    description: "Reset EVE to the starter personality.",
    parameters: { type: "object", properties: {} },
  },
];

export function resolveTrait(raw: unknown): TraitKey | null {
  if (typeof raw !== "string") return null;
  const key = raw.trim().toLowerCase().replace(/[_-]+/g, " ");
  if (TRAIT_ALIASES[key]) return TRAIT_ALIASES[key];
  const compact = key.replace(/\s+/g, "");
  if (TRAIT_ALIASES[compact]) return TRAIT_ALIASES[compact];
  if (isTraitKey(raw.trim())) return raw.trim() as TraitKey;
  const camel = TRAIT_KEYS.find((item) => item.toLowerCase() === compact);
  return camel ?? null;
}

export async function applyPersonalityTool(
  store: PersonalityStore,
  name: string,
  args: Record<string, unknown>,
): Promise<ToolResult> {
  try {
    if (name === "get_profile") {
      return { ok: true, profile: store.current() };
    }

    if (name === "reset_profile") {
      return { ok: true, profile: await store.reset() };
    }

    if (name === "set_trait") {
      const trait = resolveTrait(args.trait);
      const value = Number(args.value);
      if (!trait) return { ok: false, error: "unknown trait", profile: store.current() };
      if (!Number.isFinite(value)) return { ok: false, error: "value must be a number", profile: store.current() };
      const profile = await store.updateTraits({ [trait]: value });
      return { ok: true, profile };
    }

    if (name === "nudge_trait") {
      const trait = resolveTrait(args.trait);
      const delta = Number(args.delta);
      if (!trait) return { ok: false, error: "unknown trait", profile: store.current() };
      if (!Number.isFinite(delta)) return { ok: false, error: "delta must be a number", profile: store.current() };
      const current = store.current().traits[trait];
      const profile = await store.updateTraits({ [trait]: current + delta });
      return { ok: true, profile };
    }

    return { ok: false, error: `unknown tool ${name}`, profile: store.current() };
  } catch {
    return { ok: false, error: "personality save failed", profile: store.current() };
  }
}
