import { commandNeedsConfirm, validateExecutorCommand } from "./executor.command.js";
import { MAC_SYNTAX } from "./mac-help.js";
import type { ExecutorResult } from "./executor.hub.js";

export const MAC_TOOLS = [
  {
    type: "function" as const,
    name: "run_mac_command",
    description:
      `Run one allowed Mac helper command. Use exactly one of: ${MAC_SYNTAX.join("; ")}.`,
    parameters: {
      type: "object",
      properties: {
        confirmed: {
          type: "boolean",
          description:
            "Set true only after the user said yes out loud to the exact action. Required for SEND_MESSAGE and START_CALL.",
        },
        command: {
          type: "string",
          description:
            "Exact command, for example OPEN_CALENDAR, OPEN_APP Safari, SET_REMINDER Buy tea, SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30, or DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00.",
        },
      },
      required: ["command"],
    },
  },
];

export async function applyMacCommand(
  command: unknown,
  run?: (command: string) => Promise<ExecutorResult>,
  confirmed = false,
): Promise<ExecutorResult> {
  const valid = validateExecutorCommand(command);
  if (!valid) return { ok: false, status: "command rejected" };
  if (commandNeedsConfirm(valid) && !confirmed) {
    return {
      ok: false,
      status: "not done yet: read the action back to the user, wait for a spoken yes, then call again with confirmed true",
    };
  }
  if (!run) return { ok: false, status: "Mac executor is not connected" };
  return run(valid);
}
