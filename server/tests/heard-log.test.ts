import { describe, expect, it } from "vitest";

import { HeardLog } from "../src/heard-log.js";

describe("HeardLog", () => {
  it("keeps the newest heard text first and drops entries past 20", async () => {
    const log = new HeardLog(20);
    for (let i = 1; i <= 21; i += 1) {
      await log.record("default", `heard ${i}`);
    }
    const entries = log.list("default");
    expect(entries).toHaveLength(20);
    expect(entries[0]?.text).toBe("heard 21");
    expect(entries[19]?.text).toBe("heard 2");
    expect(entries[0]?.at).toBeTruthy();
  });

  it("keeps heard text separate per EVE id", async () => {
    const log = new HeardLog(20);
    await log.record("default", "set energy to 60");
    await log.record("kitchen", "hello kitchen");
    expect(log.list("default").map((entry) => entry.text)).toEqual(["set energy to 60"]);
    expect(log.list("kitchen").map((entry) => entry.text)).toEqual(["hello kitchen"]);
  });
});
