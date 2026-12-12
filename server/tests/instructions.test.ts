import { describe, expect, it } from "vitest";

import { InstructionLog } from "../src/instruction-log.js";

describe("InstructionLog", () => {
  it("keeps the newest instruction first and drops entries past 20", async () => {
    const log = new InstructionLog(20);
    for (let i = 1; i <= 21; i += 1) {
      await log.record("default", `instructions ${i}`);
    }
    const entries = log.list("default");
    expect(entries).toHaveLength(20);
    expect(entries[0]?.instructions).toBe("instructions 21");
    expect(entries[19]?.instructions).toBe("instructions 2");
    expect(entries[0]?.at).toBeTruthy();
  });

  it("keeps logs separate per EVE id", async () => {
    const log = new InstructionLog(20);
    await log.record("default", "default prompt");
    await log.record("kitchen", "kitchen prompt");
    expect(log.list("default").map((entry) => entry.instructions)).toEqual(["default prompt"]);
    expect(log.list("kitchen").map((entry) => entry.instructions)).toEqual(["kitchen prompt"]);
  });
});
