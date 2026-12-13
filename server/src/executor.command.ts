const APP_NAME = /^[A-Za-z0-9][A-Za-z0-9 .,'+-]{0,63}$/;
const REMINDER = /^[A-Za-z0-9][A-Za-z0-9 .,'!?-]{0,199}$/;
const MAX_COMMAND = 240;

function unsafe(value: string): boolean {
  return ["..", "/", "\\", "://", "\n", "\r"].some((mark) => value.includes(mark));
}

export function validateExecutorCommand(line: unknown): string | null {
  if (typeof line !== "string" || line.length > MAX_COMMAND || line.includes("\n") || line.includes("\r")) {
    return null;
  }
  const text = line.trim();
  if (text === "OPEN_CALENDAR" || text === "OPEN_NOTES") return text;
  if (text.startsWith("OPEN_APP ")) {
    const name = text.slice("OPEN_APP ".length).trim();
    if (!name || unsafe(name) || !APP_NAME.test(name)) return null;
    return `OPEN_APP ${name}`;
  }
  if (text.startsWith("SET_REMINDER ")) {
    const reminder = text.slice("SET_REMINDER ".length).trim();
    if (!reminder || unsafe(reminder) || !REMINDER.test(reminder)) return null;
    return `SET_REMINDER ${reminder}`;
  }
  return null;
}
