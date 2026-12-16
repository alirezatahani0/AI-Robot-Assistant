import { ACTIONS } from "./executor.actions.js";

const APP_NAME = /^[A-Za-z0-9][A-Za-z0-9 .,'+-]{0,63}$/;
const REMINDER = /^[A-Za-z0-9][A-Za-z0-9 .,'!?-]{0,199}$/;
const EVENT_TITLE = /^[A-Za-z0-9][A-Za-z0-9 .,'!?-]{0,199}$/;
const EVENT_WHEN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/;
const MAX_COMMAND = 240;

function unsafe(value: string): boolean {
  return ["..", "/", "\\", "://", "\n", "\r"].some((mark) => value.includes(mark));
}

function parseCalendarEvent(text: string): string | null {
  if (!text.startsWith("SET_CALENDAR_EVENT ")) return null;
  const body = text.slice("SET_CALENDAR_EVENT ".length).trim();
  const parts = body.split(" | ").map((part) => part.trim());
  if (parts.length !== 4) return null;
  const [title, start, end, alertRaw] = parts;
  if (!title || !EVENT_TITLE.test(title) || unsafe(title)) return null;
  if (!EVENT_WHEN.test(start) || !EVENT_WHEN.test(end)) return null;
  if (start >= end) return null;
  if (!/^\d{1,4}$/.test(alertRaw)) return null;
  const alertMinutes = Number(alertRaw);
  if (!Number.isInteger(alertMinutes) || alertMinutes < 0 || alertMinutes > 1440) return null;
  return `SET_CALENDAR_EVENT ${title} | ${start} | ${end} | ${alertMinutes}`;
}

function parseCalendarDelete(text: string): string | null {
  if (!text.startsWith("DELETE_CALENDAR_EVENT ")) return null;
  const body = text.slice("DELETE_CALENDAR_EVENT ".length).trim();
  const parts = body.split(" | ").map((part) => part.trim());
  if (parts.length !== 2) return null;
  const [title, start] = parts;
  if (!title || !EVENT_TITLE.test(title) || unsafe(title)) return null;
  if (!EVENT_WHEN.test(start)) return null;
  return `DELETE_CALENDAR_EVENT ${title} | ${start}`;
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
  const calendarEvent = parseCalendarEvent(text);
  if (calendarEvent) return calendarEvent;
  const calendarDelete = parseCalendarDelete(text);
  if (calendarDelete) return calendarDelete;
  const space = text.indexOf(" ");
  const name = space === -1 ? text : text.slice(0, space);
  const rest = space === -1 ? "" : text.slice(space + 1).trim();
  const action = Object.hasOwn(ACTIONS, name) ? ACTIONS[name] : undefined;
  if (action) {
    if (!action.takesArgs) return rest ? null : name;
    if (!rest) return null;
    const body = action.parse(rest);
    return body === null ? null : `${name} ${body}`;
  }
  return null;
}

export function commandTimeoutMs(line: string): number {
  const name = line.split(" ", 1)[0];
  return (Object.hasOwn(ACTIONS, name) ? ACTIONS[name].timeoutMs : undefined) ?? 8000;
}

const ALWAYS_CONFIRM = new Set(["DELETE_CALENDAR_EVENT"]);

export function commandNeedsConfirm(line: string): boolean {
  const name = line.split(" ", 1)[0];
  if (ALWAYS_CONFIRM.has(name)) return true;
  return Object.hasOwn(ACTIONS, name) && ACTIONS[name].needsConfirm === true;
}
