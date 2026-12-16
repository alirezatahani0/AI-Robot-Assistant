import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";

import { CoachStore, LIMITS, cleanText, levelFor, xpForLevel } from "../src/coach/store.js";

let dir = "";
let clock = new Date(2026, 11, 16, 10, 0, 0);
const now = () => clock;

async function fresh(): Promise<CoachStore> {
  const store = CoachStore.forEve(dir, "default", now);
  await store.load();
  return store;
}

beforeEach(async () => {
  dir = await mkdtemp(join(tmpdir(), "eve-coach-"));
  clock = new Date(2026, 11, 16, 10, 0, 0);
});

describe("cleanText", () => {
  it("collapses whitespace, strips control characters, and cuts long text", () => {
    expect(cleanText("  hello \n\t world\u0000 ")).toBe("hello world");
    expect(cleanText("x".repeat(500))?.length).toBe(LIMITS.text);
    expect(cleanText("   ")).toBeNull();
    expect(cleanText(42)).toBeNull();
  });
});

describe("saving and loading", () => {
  it("keeps everything across a restart", async () => {
    const first = await fresh();
    first.remember("likes oat milk");
    first.crmLog("Acme", "wants a demo");
    first.setMode("negotiation");
    first.scoreAdd("win");
    await first.flush();
    const second = await fresh();
    expect(second.memories()).toEqual(["likes oat milk"]);
    expect(second.crmList("acme")).toHaveLength(1);
    expect(second.currentMode().id).toBe("negotiation");
    expect(second.scoreSummary().wins).toBe(1);
  });

  it("starts fresh when the file is damaged", async () => {
    await writeFile(join(dir, "default.coach.json"), "{ not json");
    const store = await fresh();
    expect(store.memories()).toEqual([]);
    expect(store.currentMode().id).toBe("normal");
  });

  it("falls back to normal when the saved mode no longer exists", async () => {
    await writeFile(join(dir, "default.coach.json"), JSON.stringify({ mode: "gone" }));
    expect((await fresh()).currentMode().id).toBe("normal");
  });

  it("writes valid JSON with no half-written temp file left behind", async () => {
    const store = await fresh();
    store.remember("a");
    store.remember("b");
    await store.flush();
    JSON.parse(await readFile(join(dir, "default.coach.json"), "utf8"));
    await expect(readFile(join(dir, "default.coach.json.tmp"), "utf8")).rejects.toThrow();
  });
});

describe("mode and mode state", () => {
  it("switches modes by id or name and clears the state", async () => {
    const store = await fresh();
    store.setMode("objection dojo");
    store.setModeState("round 2, total 14");
    expect(store.snapshot().modeState).toBe("round 2, total 14");
    expect(store.setMode("Negotiation sparring")?.id).toBe("negotiation");
    expect(store.snapshot().modeState).toBe("");
  });

  it("rejects unknown modes and keeps the current one", async () => {
    const store = await fresh();
    expect(store.setMode("banana")).toBeNull();
    expect(store.currentMode().id).toBe("normal");
  });
});

describe("memory", () => {
  it("does not store the same fact twice and can forget by words", async () => {
    const store = await fresh();
    store.remember("Sam is my manager");
    store.remember("sam is my manager");
    store.remember("Allergic to nuts");
    expect(store.memories()).toHaveLength(2);
    expect(store.forget("manager")).toBe(1);
    expect(store.memories()).toEqual(["Allergic to nuts"]);
    expect(store.forget("zzz")).toBe(0);
  });

  it("keeps only the newest memories", async () => {
    const store = await fresh();
    for (let i = 0; i < LIMITS.memories + 5; i += 1) store.remember(`fact ${i}`);
    expect(store.memories()).toHaveLength(LIMITS.memories);
    expect(store.memories().at(-1)).toBe(`fact ${LIMITS.memories + 4}`);
  });
});

describe("crm log and battle cards", () => {
  it("logs and lists notes newest first, optionally per account", async () => {
    const store = await fresh();
    store.crmLog("Acme", "asked for pricing");
    store.crmLog("Globex", "meeting booked");
    store.crmLog("Acme", "sent proposal");
    expect(store.crmList().map((row) => row.note)).toEqual(["sent proposal", "meeting booked", "asked for pricing"]);
    expect(store.crmList("acme").map((row) => row.note)).toEqual(["sent proposal", "asked for pricing"]);
  });

  it("needs both an account and a note", async () => {
    const store = await fresh();
    expect(store.crmLog("", "x")).toBeNull();
    expect(store.crmLog("Acme", "")).toBeNull();
  });

  it("saves and finds battle cards without caring about case", async () => {
    const store = await fresh();
    expect(store.cardSave("Rival Corp", "They are cheaper but slow to onboard")).toEqual({ competitor: "rival corp" });
    expect(store.cardGet("RIVAL CORP")).toMatch(/cheaper/);
    expect(store.cardGet("nobody")).toBeNull();
    expect(store.cardNames()).toEqual(["rival corp"]);
  });

  it("stops accepting new cards at the limit but still updates old ones", async () => {
    const store = await fresh();
    for (let i = 0; i < LIMITS.cards; i += 1) store.cardSave(`c${i}`, "text");
    expect(store.cardSave("one more", "text")).toBeNull();
    expect(store.cardSave("c0", "new text")).not.toBeNull();
  });
});

describe("score and levels", () => {
  it("levels grow with XP", () => {
    expect(levelFor(0)).toBe(1);
    expect(levelFor(49)).toBe(1);
    expect(levelFor(50)).toBe(2);
    expect(levelFor(200)).toBe(3);
    expect(xpForLevel(3)).toBe(200);
  });

  it("pays XP for wins, deals, and every rejection", async () => {
    const store = await fresh();
    expect(store.scoreAdd("rejection").gained).toBe(10);
    expect(store.scoreAdd("win").gained).toBe(25);
    expect(store.scoreAdd("deal").gained).toBe(100);
    const summary = store.scoreSummary();
    expect(summary).toMatchObject({ xp: 135, rejections: 1, wins: 2, deals: 1 });
  });

  it("limits plain xp awards", async () => {
    const store = await fresh();
    expect(store.scoreAdd("xp", 9999).gained).toBe(500);
    expect(store.scoreAdd("xp", -5).gained).toBe(0);
    expect(store.scoreAdd("xp", "lots").gained).toBe(10);
  });

  it("queues a bell for a deal and a fanfare for a level up, once", async () => {
    const store = await fresh();
    store.scoreAdd("deal");
    expect(store.takeSounds()).toEqual(["bell", "level_up"]);
    expect(store.takeSounds()).toEqual([]);
    store.scoreAdd("rejection");
    expect(store.takeSounds()).toEqual([]);
  });

  it("keeps the log short", async () => {
    const store = await fresh();
    for (let i = 0; i < LIMITS.scoreLog + 20; i += 1) store.scoreAdd("rejection");
    expect(store.snapshot().score.log).toHaveLength(LIMITS.scoreLog);
    expect(store.scoreSummary().rejections).toBe(LIMITS.scoreLog + 20);
  });
});

describe("pipeline", () => {
  it("tracks stages and finds stale deals", async () => {
    const store = await fresh();
    store.pipelineUpdate("Acme", "proposal", 12000);
    clock = new Date(2026, 11, 20, 10, 0, 0);
    store.pipelineUpdate("Globex", "demo");
    clock = new Date(2026, 11, 25, 10, 0, 0);
    expect(store.pipelineStale(7).map((row) => row.deal)).toEqual(["acme"]);
    expect(store.pipelineList().map((row) => row.deal).sort()).toEqual(["acme", "globex"]);
  });

  it("a CRM note counts as a touch", async () => {
    const store = await fresh();
    store.pipelineUpdate("Acme", "proposal");
    clock = new Date(2026, 11, 30, 10, 0, 0);
    store.crmLog("Acme", "called back");
    expect(store.pipelineStale(7)).toEqual([]);
  });

  it("keeps lost and won deals out of the open list but can list them by stage", async () => {
    const store = await fresh();
    store.pipelineUpdate("Acme", "lost");
    store.pipelineUpdate("Globex", "won");
    store.pipelineUpdate("Initech", "demo", 5000);
    expect(store.pipelineList().map((row) => row.deal)).toEqual(["initech"]);
    expect(store.pipelineList("lost").map((row) => row.deal)).toEqual(["acme"]);
  });

  it("keeps the old value when a later update has none", async () => {
    const store = await fresh();
    store.pipelineUpdate("Acme", "demo", 5000);
    expect(store.pipelineUpdate("Acme", "proposal")?.value).toBe(5000);
  });
});

describe("anniversaries", () => {
  it("finds the ones due soon, including across the new year", async () => {
    const store = await fresh();
    clock = new Date(2026, 11, 28, 9, 0, 0);
    store.anniversaryAdd("Acme", "2021-12-30", "5 years");
    store.anniversaryAdd("Globex", "01-02");
    store.anniversaryAdd("Initech", "06-15");
    const due = store.anniversariesDue(7);
    expect(due.map((row) => [row.customer, row.inDays])).toEqual([["Acme", 2], ["Globex", 5]]);
  });

  it("counts today as zero days away", async () => {
    const store = await fresh();
    store.anniversaryAdd("Acme", "12-16");
    expect(store.anniversariesDue(0)[0].inDays).toBe(0);
  });

  it("rejects bad dates", async () => {
    const store = await fresh();
    for (const date of ["tomorrow", "13-40", "00-10", "2026-02", ""]) {
      expect(store.anniversaryAdd("Acme", date)).toBeNull();
    }
  });
});

describe("usage", () => {
  it("adds up by day and prices it when asked", async () => {
    const store = await fresh();
    store.recordUsage(1000, 500);
    clock = new Date(2026, 11, 17, 10, 0, 0);
    store.recordUsage(2000, 1000);
    const summary = store.usageSummary(10, 20);
    expect(summary.today).toMatchObject({ turns: 1, inputTokens: 2000, outputTokens: 1000 });
    expect(summary.total).toMatchObject({ turns: 2, inputTokens: 3000, outputTokens: 1500 });
    expect(summary.total.cost).toBeCloseTo((3000 * 10 + 1500 * 20) / 1_000_000);
    expect(summary.priced).toBe(true);
    expect(store.usageSummary().priced).toBe(false);
  });

  it("ignores nonsense numbers", async () => {
    const store = await fresh();
    store.recordUsage(Number.NaN, -5);
    expect(store.usageSummary().total).toMatchObject({ inputTokens: 0, outputTokens: 0 });
  });
});

describe("first touch of the day and heads-up memory", () => {
  it("is true once per day", async () => {
    const store = await fresh();
    expect(store.beginTurn()).toBe(true);
    expect(store.beginTurn()).toBe(false);
    clock = new Date(2026, 11, 17, 8, 0, 0);
    expect(store.beginTurn()).toBe(true);
    expect(store.isFirstTouchToday()).toBe(true);
  });

  it("announces a key only once", async () => {
    const store = await fresh();
    expect(store.announceOnce("meeting:1")).toBe(true);
    expect(store.announceOnce("meeting:1")).toBe(false);
    expect(store.announceOnce("meeting:2")).toBe(true);
  });

  it("remembers the last reply, trimmed", async () => {
    const store = await fresh();
    store.recordReply("  Nice one!  \n");
    expect(store.snapshot().lastReply).toBe("Nice one!");
    store.recordReply("");
    expect(store.snapshot().lastReply).toBe("Nice one!");
  });
});
