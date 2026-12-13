import { validateExecutorCommand } from "./executor.command.js";
import type { ExecutorResult } from "./executor.hub.js";

export const MAC_TOOLS = [
  {
    type: "function" as const,
    name: "run_mac_command",
    description:
      "Run one allowed Mac helper command. Use OPEN_CALENDAR, OPEN_NOTES, OPEN_APP <name>, or SET_REMINDER <text>.",
    parameters: {
      type: "object",
      properties: {
        command: {
          type: "string",
          description: "Exact command, for example OPEN_CALENDAR, OPEN_APP Safari, or SET_REMINDER Buy tea.",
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
