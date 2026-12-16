import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { commandTimeoutMs, validateExecutorCommand } from "../src/executor.command.js";
import { MAC_SYNTAX } from "../src/mac-help.js";
import { ACTIONS } from "../src/executor.actions.js";

const cases = JSON.parse(
  readFileSync(join(__dirname, "..", "..", "executor", "command_cases.json"), "utf8"),
) as { valid: Array<[string, string]>; invalid: string[] };

describe("shared Mac command cases", () => {
  for (const [line, expected] of cases.valid) {
    it(`accepts ${JSON.stringify(line)}`, () => {
      expect(validateExecutorCommand(line)).toBe(expected);
    });
  }
  for (const line of cases.invalid) {
    it(`rejects ${JSON.stringify(line)}`, () => {
      expect(validateExecutorCommand(line)).toBeNull();
    });
  }
});

describe("Mac command registry", () => {
  it("tells Eve about every registered command", () => {
    const named = MAC_SYNTAX.map((entry) => entry.split(" ")[0]);
    for (const name of Object.keys(ACTIONS)) {
      expect(named).toContain(name);
    }
  });

  it("gives slow calendar reads more time than quick commands", () => {
    expect(commandTimeoutMs("OPEN_CALENDAR")).toBe(8000);
    expect(commandTimeoutMs("NEXT_CALENDAR_EVENT")).toBeGreaterThan(8000);
  });

  it("does not treat object keys as commands", () => {
    for (const line of ["constructor", "__proto__ x", "toString"]) {
      expect(validateExecutorCommand(line)).toBeNull();
    }
  });
});
