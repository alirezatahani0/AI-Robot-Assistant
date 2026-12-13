import { describe, expect, it } from "vitest";

import { validateExecutorCommand } from "../src/executor.command.js";
import { applyMacCommand, MAC_TOOLS } from "../src/mac-command.js";
import { compileInstructions } from "../src/personality/compile.js";
import { DEFAULT_PERSONALITY } from "../src/personality/defaults.js";
import { PERSONALITY_TOOLS } from "../src/personality/tools.js";

describe("Mac voice commands", () => {
  it("offers run_mac_command beside the personality tools", () => {
    const names = [...PERSONALITY_TOOLS, ...MAC_TOOLS].map((tool) => tool.name);
    expect(names).toContain("run_mac_command");
    expect(names).toContain("set_trait");
  });

  it("tells Eve she can do the Mac action and must confirm only after success", () => {
    const text = compileInstructions(DEFAULT_PERSONALITY);
    expect(text).toContain("run_mac_command");
    expect(text).toMatch(/can do/i);
    expect(text).toMatch(/will do/i);
    expect(text).toContain("OPEN_CALENDAR");
    expect(text).toContain("OPEN_NOTES");
    expect(text).toContain("OPEN_APP");
    expect(text).toContain("SET_REMINDER");
    expect(text).toMatch(/only after/i);
    expect(text).toMatch(/did not happen/i);
  });

  it("sends a validated OPEN_CALENDAR command to the Mac helper", async () => {
    const seen: string[] = [];
    const result = await applyMacCommand("OPEN_CALENDAR", async (command) => {
      seen.push(command);
      return { ok: true, status: "opened Calendar" };
    });
    expect(seen).toEqual(["OPEN_CALENDAR"]);
    expect(result).toEqual({ ok: true, status: "opened Calendar" });
  });

  it("rejects a command the helper is not allowed to run", async () => {
    let called = false;
    const result = await applyMacCommand("OPEN_URL https://example.com", async () => {
      called = true;
      return { ok: true, status: "opened" };
    });
    expect(called).toBe(false);
    expect(result.ok).toBe(false);
    expect(result.status).toMatch(/rejected/i);
    expect(validateExecutorCommand("OPEN_URL https://example.com")).toBeNull();
  });

  it("returns the helper failure when Calendar does not open", async () => {
    const result = await applyMacCommand("OPEN_CALENDAR", async () => ({
      ok: false,
      status: "Mac executor is not connected",
    }));
    expect(result).toEqual({ ok: false, status: "Mac executor is not connected" });
  });
});
