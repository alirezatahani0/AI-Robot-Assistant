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
    expect(text).toContain("SET_CALENDAR_EVENT");
    expect(text).toContain("DELETE_CALENDAR_EVENT");
    expect(text).toMatch(/ask for the day or time/i);
    expect(text).toMatch(/do not call run_mac_command until/i);
    expect(text).toMatch(/30/);
    expect(text).toMatch(/only after/i);
    expect(text).toMatch(/did not happen/i);
    expect(text).toMatch(/remove|delete/i);
  });

  it("documents SET_CALENDAR_EVENT on run_mac_command", () => {
    const tool = MAC_TOOLS.find((entry) => entry.name === "run_mac_command");
    expect(tool?.description).toContain("SET_CALENDAR_EVENT");
  });

  it("documents DELETE_CALENDAR_EVENT on run_mac_command", () => {
    const tool = MAC_TOOLS.find((entry) => entry.name === "run_mac_command");
    expect(tool?.description).toContain("DELETE_CALENDAR_EVENT");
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
    const result = await applyMacCommand("OPEN_FILE /etc/passwd", async () => {
      called = true;
      return { ok: true, status: "opened" };
    });
    expect(called).toBe(false);
    expect(result.ok).toBe(false);
    expect(result.status).toMatch(/rejected/i);
    expect(validateExecutorCommand("OPEN_FILE /etc/passwd")).toBeNull();
  });

  it("returns the helper failure when Calendar does not open", async () => {
    const result = await applyMacCommand("OPEN_CALENDAR", async () => ({
      ok: false,
      status: "Mac executor is not connected",
    }));
    expect(result).toEqual({ ok: false, status: "Mac executor is not connected" });
  });

  it("accepts a normalized SET_CALENDAR_EVENT line", () => {
    const line =
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30";
    expect(validateExecutorCommand(line)).toBe(line);
    expect(
      validateExecutorCommand(
        "SET_CALENDAR_EVENT Lunch with Sam  |  2026-12-16T12:00:00  |  2026-12-16T13:00:00  |  30",
      ),
    ).toBe(line);
  });

  it("rejects unsafe or incomplete SET_CALENDAR_EVENT lines", () => {
    const bad = [
      "SET_CALENDAR_EVENT Lunch | Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T13:00:00 | 2026-12-16T12:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T12:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | -1",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 1441",
      "SET_CALENDAR_EVENT Lunch with Sam | 2026-12-16 12:00:00 | 2026-12-16T13:00:00 | 30",
      "SET_CALENDAR_EVENT Lunch $(whoami) | 2026-12-16T12:00:00 | 2026-12-16T13:00:00 | 30",
    ];
    for (const line of bad) {
      expect(validateExecutorCommand(line)).toBeNull();
    }
  });

  it("accepts a zero-minute calendar alert", () => {
    const line =
      "SET_CALENDAR_EVENT Standup | 2026-12-16T09:00:00 | 2026-12-16T09:15:00 | 0";
    expect(validateExecutorCommand(line)).toBe(line);
  });

  it("accepts a normalized DELETE_CALENDAR_EVENT line", () => {
    const line = "DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16T12:00:00";
    expect(validateExecutorCommand(line)).toBe(line);
    expect(
      validateExecutorCommand(
        "DELETE_CALENDAR_EVENT Lunch with Sam  |  2026-12-16T12:00:00",
      ),
    ).toBe(line);
  });

  it("rejects unsafe or incomplete DELETE_CALENDAR_EVENT lines", () => {
    const bad = [
      "DELETE_CALENDAR_EVENT Lunch | Sam | 2026-12-16T12:00:00",
      "DELETE_CALENDAR_EVENT Lunch with Sam | 2026-12-16 12:00:00",
      "DELETE_CALENDAR_EVENT Lunch $(whoami) | 2026-12-16T12:00:00",
      "DELETE_CALENDAR_EVENT | 2026-12-16T12:00:00",
    ];
    for (const line of bad) {
      expect(validateExecutorCommand(line)).toBeNull();
    }
  });

  describe("spoken confirmation", () => {
    const sent: string[] = [];
    const run = async (command: string) => {
      sent.push(command);
      return { ok: true, status: "message sent to Sam" };
    };

    it("will not send a message until the user has said yes", async () => {
      sent.length = 0;
      const result = await applyMacCommand("SEND_MESSAGE Sam | Running late", run);
      expect(result.ok).toBe(false);
      expect(result.status).toMatch(/confirm|yes/i);
      expect(sent).toEqual([]);
    });

    it("sends once confirmed", async () => {
      sent.length = 0;
      const result = await applyMacCommand("SEND_MESSAGE Sam | Running late", run, true);
      expect(result.ok).toBe(true);
      expect(sent).toEqual(["SEND_MESSAGE Sam | Running late"]);
    });

    it("also guards calls", async () => {
      sent.length = 0;
      expect((await applyMacCommand("START_CALL +4915112345678", run)).ok).toBe(false);
      expect((await applyMacCommand("START_CALL +4915112345678", run, true)).ok).toBe(true);
    });

    it("does not ask for confirmation on harmless reads", async () => {
      sent.length = 0;
      expect((await applyMacCommand("GET_BATTERY", run)).ok).toBe(true);
      expect(sent).toEqual(["GET_BATTERY"]);
    });

    it("still rejects bad commands even when confirmed", async () => {
      sent.length = 0;
      const result = await applyMacCommand("SEND_MESSAGE Sam; id | hi", run, true);
      expect(result.ok).toBe(false);
      expect(sent).toEqual([]);
    });

    it("exposes a confirmed flag on the tool", () => {
      const tool = MAC_TOOLS.find((entry) => entry.name === "run_mac_command");
      expect(tool?.parameters.properties).toHaveProperty("confirmed");
    });

    it("tells Eve to ask before sending", () => {
      const text = compileInstructions(DEFAULT_PERSONALITY);
      expect(text).toMatch(/SEND_MESSAGE/);
      expect(text).toMatch(/confirmed true/);
    });
  });
});
