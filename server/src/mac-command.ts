import { validateExecutorCommand } from "./executor.command.js";
import type { ExecutorResult } from "./executor.hub.js";

export const MAC_TOOLS = [
  {
    type: "function" as const,
    name: "run_mac_command",
    description:
      "Run one allowed Mac helper command. Use OPEN_CALENDAR, OPEN_NOTES, OPEN_APP <name>, SET_REMINDER <text>, or SET_CALENDAR_EVENT <title> | <start> | <end> | <alert_minutes>.",
    parameters: {
      type: "object",
      properties: {
        command: {
          type: "string",
          description:
            "Exact command, for example OPEN_CALENDAR, OPEN_APP Safari, SET_REMINDER Buy tea, or SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30.",
        },
      },
      required: ["command"],
    },
  },
];

export async function applyMacCommand(
  command: unknown,
  run?: (command: string) => Promise<ExecutorResult>,
): Promise<ExecutorResult> {
  const valid = validateExecutorCommand(command);
  if (!valid) return { ok: false, status: "command rejected" };
  if (!run) return { ok: false, status: "Mac executor is not connected" };
  return run(valid);
}
