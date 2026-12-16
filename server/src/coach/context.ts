import { BUZZWORDS, CHALLENGES, listModes } from "./modes.js";
import { CoachStore, dayKey } from "./store.js";

function dayOfYear(date: Date): number {
  const start = new Date(date.getFullYear(), 0, 0);
  return Math.floor((date.getTime() - start.getTime()) / 86_400_000);
}

export function buzzwordFor(date: Date): string {
  return BUZZWORDS[dayOfYear(date) % BUZZWORDS.length];
}

export function challengeFor(date: Date): string {
  return CHALLENGES[(dayOfYear(date) + date.getFullYear()) % CHALLENGES.length];
}

export function weekendLine(date: Date): string {
  const day = date.getDay();
  if (day === 0 || day === 6) return "It is the weekend. Keep work talk light unless the user brings it up.";
  if (day === 5) {
    const hoursLeft = Math.max(0, 17 - (date.getHours() + date.getMinutes() / 60));
    if (hoursLeft <= 0) return "It is Friday evening. Friday mode: cheerful and relaxed. The week is over.";
    return `It is Friday. Friday mode: cheerful and relaxed. About ${Math.round(hoursLeft)} hours until the weekend.`;
  }
  const days = 5 - day;
  return `It is ${["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"][day]}. ${days} ${days === 1 ? "day" : "days"} until Friday.`;
}

export function compileCoachContext(coach: CoachStore, now: Date = new Date()): string {
  const data = coach.snapshot();
  const lines: string[] = ["", "# Coach"];

  const mode = coach.currentMode();
  if (mode.id !== "normal") {
    lines.push(`Active mode: ${mode.name}. ${mode.prompt}`);
    if (data.modeState) lines.push(`Where the mode left off: ${data.modeState}`);
    lines.push("If the user says to stop or go back to normal, call set_mode with normal.");
  }
  lines.push(
    "Modes you can switch to with set_mode: " +
      listModes()
        .filter((item) => item.id !== "normal")
        .map((item) => `${item.id} (${item.name})`)
        .join(", ") +
      ". Call list_modes if asked what you can do. Personality packs (coach, hype, deadpan, zen) change your traits with apply_pack.",
  );

  if (data.memories.length) {
    lines.push("What you remember about the user (use it naturally, do not recite it):");
    for (const text of coach.memories().slice(-15)) lines.push(`- ${text}`);
  }
  lines.push(
    "When the user tells you something worth keeping, or says remember, call memory with action remember. If they say forget something, call memory with action forget.",
  );

  if (data.lastReply) lines.push(`Your last reply was: "${data.lastReply}". Use it for continuity if the user is answering it.`);

  const score = coach.scoreSummary();
  if (score.xp > 0) {
    lines.push(
      `Scoreboard: level ${score.level}, ${score.xp} XP (${score.toNextLevel} to the next level), ${score.wins} wins, ${score.deals} deals closed, ${score.rejections} rejections collected.`,
    );
  }
  lines.push(
    "Use score when the user reports a win (kind win), a closed deal (kind deal), or a no from a prospect (kind rejection: every no earns XP, so cheer them on). Celebrate level ups. 'What's my score' means call score with action show.",
  );

  const due = coach.anniversariesDue(7);
  if (due.length) {
    lines.push(
      "Customer anniversaries coming up: " +
        due.map((row) => `${row.customer} (${row.inDays === 0 ? "today" : `in ${row.inDays} days`}${row.note ? `, ${row.note}` : ""})`).join("; ") +
        ". Mention them briefly when it fits.",
    );
  }
  const stale = coach.pipelineStale(7);
  if (stale.length) {
    lines.push(
      `Stale deals with no touch for a week: ${stale.slice(0, 5).map((row) => row.deal).join(", ")}. Nag the user gently to follow up when it fits.`,
    );
  }

  lines.push(weekendLine(now));
  if (coach.isFirstTouchToday()) {
    lines.push(
      `This is the first touch today (${dayKey(now)}). Start with a short, warm good morning in the user's language. Buzzword of the day: ${buzzwordFor(now)}; use it once, jokingly. Today's challenge: ${challengeFor(now)} Offer it, and when they finish it call score with action add, kind xp, amount 20.`,
    );
  } else {
    lines.push(`If asked, today's challenge is: ${challengeFor(now)} and the buzzword of the day is ${buzzwordFor(now)}.`);
  }

  lines.push(
    "Sales helpers: crm (log notes per account, or list them), battle_card (save or get what to say about a competitor), pipeline (update a deal's stage, list open deals, find stale ones). A voice CRM log is only a local notebook on this robot.",
    "For a follow-up email, write it in your head, read the short version aloud, then ask for the address and call DRAFT_MAIL (never send).",
    "If asked to pitch or explain in a style ('like I'm ten', 'for a skeptical CEO'), do exactly that in under four sentences. For price, discount, or ROI math, state the numbers back, compute carefully, and say the result with the formula in one line.",
    "For time zones, work out the other city's time from GET_TIME if the user wants it exact. For a name pronunciation, say the name slowly, syllable by syllable, in the way the user's language would.",
    "Now and then, about one reply in ten, you may add a very short playful hype line or an easter egg. Never when the user is stressed.",
    "set_speaker_volume changes how loud your voice is (direction up or down, or a level). usage tells how many turns and tokens were used. alerts turns the spoken meeting heads-up (meetings) and the unprompted nudges (proactive) on or off.",
  );

  return lines.join("\n");
}
