import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";

import { findMode, DEFAULT_MODE_ID, type Mode } from "./modes.js";

export type ScoreKind = "win" | "rejection" | "deal" | "xp";

export type CoachData = {
  mode: string;
  modeState: string;
  memories: Array<{ id: string; text: string; at: string }>;
  crm: Array<{ account: string; note: string; at: string }>;
  cards: Record<string, { text: string; at: string }>;
  score: {
    xp: number;
    rejections: number;
    wins: number;
    deals: number;
    log: Array<{ at: string; kind: ScoreKind; amount: number; reason: string }>;
  };
  pipeline: Record<string, { stage: string; value: number | null; touchedAt: string }>;
  anniversaries: Array<{ customer: string; date: string; note: string }>;
  lastReply: string;
  lastSeenDate: string;
  usage: {
    turns: number;
    inputTokens: number;
    outputTokens: number;
    days: Record<string, { turns: number; inputTokens: number; outputTokens: number }>;
  };
  settings: { gain: number | null; proactive: boolean; meetings: boolean };
  announced: Record<string, string>;
};

export const LIMITS = {
  memories: 40,
  crm: 300,
  cards: 40,
  scoreLog: 100,
  pipeline: 100,
  anniversaries: 100,
  text: 300,
  name: 60,
  days: 120,
};

export const XP_FOR: Record<ScoreKind, number> = { win: 25, rejection: 10, deal: 100, xp: 0 };

function empty(): CoachData {
  return {
    mode: DEFAULT_MODE_ID,
    modeState: "",
    memories: [],
    crm: [],
    cards: {},
    score: { xp: 0, rejections: 0, wins: 0, deals: 0, log: [] },
    pipeline: {},
    anniversaries: [],
    lastReply: "",
    lastSeenDate: "",
    usage: { turns: 0, inputTokens: 0, outputTokens: 0, days: {} },
    settings: { gain: null, proactive: false, meetings: true },
    announced: {},
  };
}

export function cleanText(value: unknown, max = LIMITS.text): string | null {
  if (typeof value !== "string") return null;
  const text = value.replace(/[\u0000-\u001f\u007f]+/g, " ").replace(/\s+/g, " ").trim();
  if (!text) return null;
  return text.slice(0, max);
}

export function levelFor(xp: number): number {
  return Math.floor(Math.sqrt(Math.max(0, xp) / 50)) + 1;
}

export function xpForLevel(level: number): number {
  return (level - 1) * (level - 1) * 50;
}

export function dayKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export class CoachStore {
  private data: CoachData = empty();
  private sounds: string[] = [];
  private firstToday = false;
  private writing: Promise<void> = Promise.resolve();

  constructor(
    private readonly path: string,
    private readonly now: () => Date = () => new Date(),
  ) {}

  static forEve(dir: string, id: string, now?: () => Date): CoachStore {
    return new CoachStore(join(dir, `${id}.coach.json`), now);
  }

  async load(): Promise<void> {
    try {
      const raw = JSON.parse(await readFile(this.path, "utf8")) as Partial<CoachData>;
      this.data = { ...empty(), ...raw, score: { ...empty().score, ...(raw.score ?? {}) }, usage: { ...empty().usage, ...(raw.usage ?? {}) }, settings: { ...empty().settings, ...(raw.settings ?? {}) } };
      if (!findMode(this.data.mode)) this.data.mode = DEFAULT_MODE_ID;
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code !== "ENOENT") {
        console.error(`Coach data could not be read, starting fresh: ${String(err)}`);
      }
      this.data = empty();
    }
  }

  snapshot(): CoachData {
    return JSON.parse(JSON.stringify(this.data)) as CoachData;
  }

  private save(): Promise<void> {
    const body = JSON.stringify(this.data, null, 1);
    this.writing = this.writing.then(async () => {
      await mkdir(dirname(this.path), { recursive: true });
      const temp = `${this.path}.tmp`;
      await writeFile(temp, body);
      await rename(temp, this.path);
    });
    return this.writing.catch((err) => {
      console.error(`Coach data save failed: ${String(err)}`);
    });
  }

  flush(): Promise<void> {
    return this.writing;
  }

  // --- turn bookkeeping -------------------------------------------------

  /** Call once at the start of a touch. Returns true on the first touch of the day. */
  beginTurn(): boolean {
    const today = dayKey(this.now());
    this.firstToday = this.data.lastSeenDate !== today;
    if (this.firstToday) {
      this.data.lastSeenDate = today;
      void this.save();
    }
    return this.firstToday;
  }

  isFirstTouchToday(): boolean {
    return this.firstToday;
  }

  recordReply(text: string): void {
    const clean = cleanText(text, 400);
    if (!clean) return;
    this.data.lastReply = clean;
    void this.save();
  }

  recordUsage(inputTokens: number, outputTokens: number): void {
    const input = Number.isFinite(inputTokens) ? Math.max(0, Math.round(inputTokens)) : 0;
    const output = Number.isFinite(outputTokens) ? Math.max(0, Math.round(outputTokens)) : 0;
    const key = dayKey(this.now());
    const usage = this.data.usage;
    usage.turns += 1;
    usage.inputTokens += input;
    usage.outputTokens += output;
    const day = usage.days[key] ?? { turns: 0, inputTokens: 0, outputTokens: 0 };
    day.turns += 1;
    day.inputTokens += input;
    day.outputTokens += output;
    usage.days[key] = day;
    const keys = Object.keys(usage.days).sort();
    for (const old of keys.slice(0, Math.max(0, keys.length - LIMITS.days))) delete usage.days[old];
    void this.save();
  }

  usageSummary(pricePerMillionIn = 0, pricePerMillionOut = 0) {
    const key = dayKey(this.now());
    const today = this.data.usage.days[key] ?? { turns: 0, inputTokens: 0, outputTokens: 0 };
    const cost = (u: { inputTokens: number; outputTokens: number }) =>
      (u.inputTokens * pricePerMillionIn + u.outputTokens * pricePerMillionOut) / 1_000_000;
    const total = this.data.usage;
    return {
      today: { ...today, cost: cost(today) },
      total: { turns: total.turns, inputTokens: total.inputTokens, outputTokens: total.outputTokens, cost: cost(total) },
      priced: pricePerMillionIn > 0 || pricePerMillionOut > 0,
    };
  }

  // --- mode -------------------------------------------------------------

  currentMode(): Mode {
    return findMode(this.data.mode) ?? findMode(DEFAULT_MODE_ID)!;
  }

  setMode(raw: unknown): Mode | null {
    const mode = findMode(raw);
    if (!mode) return null;
    this.data.mode = mode.id;
    this.data.modeState = "";
    void this.save();
    return mode;
  }

  setModeState(raw: unknown): string {
    const text = cleanText(raw, LIMITS.text) ?? "";
    this.data.modeState = text;
    void this.save();
    return text;
  }

  // --- memory -----------------------------------------------------------

  remember(raw: unknown): { id: string; text: string } | null {
    const text = cleanText(raw);
    if (!text) return null;
    const existing = this.data.memories.find((item) => item.text.toLowerCase() === text.toLowerCase());
    if (existing) return { id: existing.id, text: existing.text };
    const id = String(Date.now().toString(36)) + Math.random().toString(36).slice(2, 5);
    this.data.memories.push({ id, text, at: this.now().toISOString() });
    if (this.data.memories.length > LIMITS.memories) this.data.memories.shift();
    void this.save();
    return { id, text };
  }

  forget(raw: unknown): number {
    const needle = cleanText(raw)?.toLowerCase();
    if (!needle) return 0;
    const before = this.data.memories.length;
    this.data.memories = this.data.memories.filter(
      (item) => item.id !== needle && !item.text.toLowerCase().includes(needle),
    );
    const removed = before - this.data.memories.length;
    if (removed) void this.save();
    return removed;
  }

  memories(): string[] {
    return this.data.memories.map((item) => item.text);
  }

  // --- CRM log ----------------------------------------------------------

  crmLog(accountRaw: unknown, noteRaw: unknown): { account: string; note: string } | null {
    const account = cleanText(accountRaw, LIMITS.name);
    const note = cleanText(noteRaw);
    if (!account || !note) return null;
    this.data.crm.push({ account, note, at: this.now().toISOString() });
    if (this.data.crm.length > LIMITS.crm) this.data.crm.shift();
    const deal = this.data.pipeline[account.toLowerCase()];
    if (deal) deal.touchedAt = this.now().toISOString();
    void this.save();
    return { account, note };
  }

  crmList(accountRaw?: unknown, limit = 5): Array<{ account: string; note: string; at: string }> {
    const account = cleanText(accountRaw, LIMITS.name)?.toLowerCase();
    const rows = account
      ? this.data.crm.filter((row) => row.account.toLowerCase().includes(account))
      : this.data.crm;
    return rows.slice(-limit).reverse();
  }

  // --- battle cards -----------------------------------------------------

  cardSave(nameRaw: unknown, textRaw: unknown): { competitor: string } | null {
    const name = cleanText(nameRaw, LIMITS.name);
    const text = cleanText(textRaw, 600);
    if (!name || !text) return null;
    const key = name.toLowerCase();
    if (!this.data.cards[key] && Object.keys(this.data.cards).length >= LIMITS.cards) return null;
    this.data.cards[key] = { text, at: this.now().toISOString() };
    void this.save();
    return { competitor: key };
  }

  cardGet(nameRaw: unknown): string | null {
    const name = cleanText(nameRaw, LIMITS.name)?.toLowerCase();
    return name ? (this.data.cards[name]?.text ?? null) : null;
  }

  cardNames(): string[] {
    return Object.keys(this.data.cards);
  }

  // --- score ------------------------------------------------------------

  scoreAdd(kind: ScoreKind, amountRaw?: unknown, reasonRaw?: unknown) {
    const reason = cleanText(reasonRaw, 120) ?? "";
    let amount = XP_FOR[kind];
    if (kind === "xp") {
      const given = Number(amountRaw);
      amount = Number.isFinite(given) ? Math.max(0, Math.min(500, Math.round(given))) : 10;
    }
    const before = levelFor(this.data.score.xp);
    const score = this.data.score;
    score.xp += amount;
    if (kind === "win") score.wins += 1;
    if (kind === "rejection") score.rejections += 1;
    if (kind === "deal") {
      score.deals += 1;
      score.wins += 1;
      this.sounds.push("bell");
    }
    score.log.push({ at: this.now().toISOString(), kind, amount, reason });
    if (score.log.length > LIMITS.scoreLog) score.log.shift();
    const level = levelFor(score.xp);
    if (level > before) this.sounds.push("level_up");
    void this.save();
    return { ...this.scoreSummary(), gained: amount, leveledUp: level > before };
  }

  scoreSummary() {
    const { xp, rejections, wins, deals } = this.data.score;
    const level = levelFor(xp);
    return { xp, level, toNextLevel: xpForLevel(level + 1) - xp, rejections, wins, deals };
  }

  takeSounds(): string[] {
    const out = this.sounds;
    this.sounds = [];
    return out;
  }

  queueSound(name: string): void {
    this.sounds.push(name);
  }

  // --- pipeline ---------------------------------------------------------

  pipelineUpdate(dealRaw: unknown, stageRaw: unknown, valueRaw?: unknown) {
    const deal = cleanText(dealRaw, LIMITS.name);
    const stage = cleanText(stageRaw, 30)?.toLowerCase();
    if (!deal || !stage) return null;
    const key = deal.toLowerCase();
    if (!this.data.pipeline[key] && Object.keys(this.data.pipeline).length >= LIMITS.pipeline) return null;
    const value = Number(valueRaw);
    const previous = this.data.pipeline[key];
    this.data.pipeline[key] = {
      stage,
      value: valueRaw !== undefined && Number.isFinite(value) && value >= 0 ? Math.round(value) : (previous?.value ?? null),
      touchedAt: this.now().toISOString(),
    };
    void this.save();
    return { deal: key, ...this.data.pipeline[key] };
  }

  pipelineList(stageRaw?: unknown) {
    const stage = cleanText(stageRaw, 30)?.toLowerCase();
    return Object.entries(this.data.pipeline)
      .filter(([, row]) => (stage ? row.stage === stage : row.stage !== "lost" && row.stage !== "won"))
      .map(([deal, row]) => ({ deal, ...row }))
      .sort((a, b) => b.touchedAt.localeCompare(a.touchedAt));
  }

  pipelineStale(days = 7) {
    const cutoff = this.now().getTime() - days * 86_400_000;
    return this.pipelineList().filter((row) => new Date(row.touchedAt).getTime() < cutoff);
  }

  // --- anniversaries ----------------------------------------------------

  anniversaryAdd(customerRaw: unknown, dateRaw: unknown, noteRaw?: unknown) {
    const customer = cleanText(customerRaw, LIMITS.name);
    const date = typeof dateRaw === "string" ? dateRaw.trim() : "";
    if (!customer || !/^(\d{4}-)?\d{2}-\d{2}$/.test(date)) return null;
    const [month, day] = date.slice(-5).split("-").map(Number);
    if (month < 1 || month > 12 || day < 1 || day > 31) return null;
    const note = cleanText(noteRaw, 120) ?? "";
    this.data.anniversaries = this.data.anniversaries.filter(
      (row) => row.customer.toLowerCase() !== customer.toLowerCase(),
    );
    this.data.anniversaries.push({ customer, date: date.slice(-5), note });
    if (this.data.anniversaries.length > LIMITS.anniversaries) this.data.anniversaries.shift();
    void this.save();
    return { customer, date: date.slice(-5), note };
  }

  anniversaries() {
    return [...this.data.anniversaries];
  }

  anniversariesDue(withinDays = 7) {
    const today = new Date(this.now());
    today.setHours(0, 0, 0, 0);
    const due: Array<{ customer: string; date: string; note: string; inDays: number }> = [];
    for (const row of this.data.anniversaries) {
      const [month, day] = row.date.split("-").map(Number);
      let next = new Date(today.getFullYear(), month - 1, day);
      if (next < today) next = new Date(today.getFullYear() + 1, month - 1, day);
      const inDays = Math.round((next.getTime() - today.getTime()) / 86_400_000);
      if (inDays <= withinDays) due.push({ ...row, inDays });
    }
    return due.sort((a, b) => a.inDays - b.inDays);
  }

  // --- settings ---------------------------------------------------------

  setGain(gain: number): void {
    this.data.settings.gain = gain;
    void this.save();
  }

  savedGain(): number | null {
    return this.data.settings.gain;
  }

  setProactive(on: boolean): void {
    this.data.settings.proactive = on;
    void this.save();
  }

  proactive(): boolean {
    return this.data.settings.proactive;
  }

  setMeetings(on: boolean): void {
    this.data.settings.meetings = on;
    void this.save();
  }

  meetingsOn(): boolean {
    return this.data.settings.meetings;
  }

  /** True the first time a key is seen, so a heads-up is only spoken once. */
  announceOnce(key: string): boolean {
    if (this.data.announced[key]) return false;
    this.data.announced[key] = this.now().toISOString();
    const keys = Object.keys(this.data.announced).sort((a, b) =>
      this.data.announced[a].localeCompare(this.data.announced[b]),
    );
    for (const old of keys.slice(0, Math.max(0, keys.length - 200))) delete this.data.announced[old];
    void this.save();
    return true;
  }
}
