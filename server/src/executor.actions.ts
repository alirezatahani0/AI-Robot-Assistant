// Exact Mac commands the server will forward. Mirrors executor/registry.py and executor/act_*.py.
// Both sides check every line, and executor/command_cases.json keeps them in step.

const EVENT_WHEN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$/;
export const PLAIN_TEXT = /^[A-Za-z0-9][A-Za-z0-9 .,'!?:()-]{0,199}$/;
export const SHORT_NAME = /^[A-Za-z0-9][A-Za-z0-9 .,'+-]{0,63}$/;

export type ActionSpec = {
  takesArgs: boolean;
  parse: (body: string) => string | null;
  timeoutMs?: number;
  /** The user must say yes out loud before this runs. */
  needsConfirm?: boolean;
};

export function unsafe(value: string): boolean {
  return ["..", "/", "\\", "://", "\n", "\r", "\0"].some((mark) => value.includes(mark));
}

export function plainText(value: string, pattern: RegExp = PLAIN_TEXT): string | null {
  const text = value.trim();
  if (!text || unsafe(text) || !pattern.test(text)) return null;
  return text;
}

export function splitFields(body: string, count: number): string[] | null {
  const parts = body.split(" | ").map((part) => part.trim());
  if (parts.length !== count || parts.some((part) => part === "")) return null;
  return parts;
}

export function isoTime(value: string): string | null {
  if (!EVENT_WHEN.test(value)) return null;
  const [datePart, timePart] = value.split("T");
  const [y, mo, d] = datePart.split("-").map(Number);
  const [h, mi, s] = timePart.split(":").map(Number);
  const stamp = new Date(y, mo - 1, d, h, mi, s);
  const real =
    stamp.getFullYear() === y &&
    stamp.getMonth() === mo - 1 &&
    stamp.getDate() === d &&
    stamp.getHours() === h &&
    stamp.getMinutes() === mi &&
    stamp.getSeconds() === s;
  return real ? value : null;
}

export function wholeNumber(value: string, low: number, high: number): number | null {
  if (!/^\d{1,5}$/.test(value)) return null;
  const number = Number(value);
  return number >= low && number <= high ? number : null;
}

export const ACTIONS: Record<string, ActionSpec> = {};

const SLOW_CALENDAR_MS = 30_000;
const MAX_WINDOW_DAYS = 62;

function ms(value: string): number {
  return new Date(value).getTime();
}

ACTIONS.LIST_CALENDAR_EVENTS = {
  takesArgs: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 2);
    if (!parts) return null;
    const [start, end] = parts;
    if (!isoTime(start) || !isoTime(end) || start >= end) return null;
    if (ms(end) - ms(start) > MAX_WINDOW_DAYS * 86_400_000) return null;
    return `${start} | ${end}`;
  },
};

ACTIONS.NEXT_CALENDAR_EVENT = {
  takesArgs: false,
  timeoutMs: SLOW_CALENDAR_MS,
  parse: (body) => body,
};

const noArgs = (body: string): string => body;

ACTIONS.RUN_SHORTCUT = {
  takesArgs: true,
  timeoutMs: 30_000,
  parse: (body) => plainText(body, SHORT_NAME),
};

ACTIONS.LIST_SHORTCUTS = { takesArgs: false, parse: noArgs };

ACTIONS.SET_FOCUS = {
  takesArgs: true,
  timeoutMs: 30_000,
  parse: (body) => (body === "on" || body === "off" ? body : null),
};

ACTIONS.START_TIMER = {
  takesArgs: true,
  parse(body) {
    const parts = splitFields(body, 2);
    if (!parts) return null;
    const seconds = wholeNumber(parts[0], 5, 12 * 3600);
    const label = plainText(parts[1], SHORT_NAME);
    if (seconds === null || !label) return null;
    return `${seconds} | ${label}`;
  },
};

ACTIONS.CANCEL_TIMER = { takesArgs: true, parse: (body) => plainText(body, SHORT_NAME) };

ACTIONS.LIST_TIMERS = { takesArgs: false, parse: noArgs };

ACTIONS.UPDATE_CALENDAR_EVENT = {
  takesArgs: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 5);
    if (!parts) return null;
    const [title, oldStart, newTitle, newStart, newEnd] = parts;
    if (!plainText(title) || !plainText(newTitle)) return null;
    if (!isoTime(oldStart) || !isoTime(newStart) || !isoTime(newEnd)) return null;
    if (newStart >= newEnd) return null;
    return `${title} | ${oldStart} | ${newTitle} | ${newStart} | ${newEnd}`;
  },
};

ACTIONS.FIND_FREE_TIME = {
  takesArgs: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 3);
    if (!parts) return null;
    const [start, end, minutesRaw] = parts;
    if (!isoTime(start) || !isoTime(end) || start >= end) return null;
    if (ms(end) - ms(start) > 14 * 86_400_000) return null;
    const minutes = wholeNumber(minutesRaw, 5, 480);
    if (minutes === null) return null;
    return `${start} | ${end} | ${minutes}`;
  },
};

ACTIONS.LIST_REMINDERS = { takesArgs: false, timeoutMs: SLOW_CALENDAR_MS, parse: noArgs };

function titleAndText(body: string): string | null {
  const parts = splitFields(body, 2);
  if (!parts) return null;
  const title = plainText(parts[0]);
  const text = plainText(parts[1]);
  return title && text ? `${title} | ${text}` : null;
}

ACTIONS.CREATE_NOTE = { takesArgs: true, parse: titleAndText };
ACTIONS.APPEND_NOTE = { takesArgs: true, parse: titleAndText };
ACTIONS.READ_NOTE = { takesArgs: true, timeoutMs: SLOW_CALENDAR_MS, parse: (body) => plainText(body) };
ACTIONS.SEARCH_NOTES = { takesArgs: true, timeoutMs: SLOW_CALENDAR_MS, parse: (body) => plainText(body) };

const onOff = (body: string): string | null => (body === "on" || body === "off" ? body : null);

ACTIONS.SET_VOLUME = {
  takesArgs: true,
  parse(body) {
    const level = wholeNumber(body, 0, 100);
    return level === null ? null : String(level);
  },
};
ACTIONS.MUTE = { takesArgs: true, parse: onOff };
ACTIONS.SET_DARKMODE = { takesArgs: true, parse: onOff };
ACTIONS.TOGGLE_DARKMODE = { takesArgs: false, parse: noArgs };
ACTIONS.LOCK_SCREEN = { takesArgs: false, parse: noArgs };
ACTIONS.SLEEP_DISPLAY = { takesArgs: false, parse: noArgs };
ACTIONS.TAKE_SCREENSHOT = { takesArgs: false, timeoutMs: 15_000, parse: noArgs };
ACTIONS.GET_BATTERY = { takesArgs: false, parse: noArgs };
ACTIONS.GET_WIFI = { takesArgs: false, parse: noArgs };
ACTIONS.GET_TIME = { takesArgs: false, parse: noArgs };
ACTIONS.GET_WEATHER = { takesArgs: false, timeoutMs: 15_000, parse: noArgs };

const URL_PATTERN =
  /^https:\/\/[A-Za-z0-9][A-Za-z0-9.-]{0,120}(?::\d{2,5})?(?:\/[A-Za-z0-9._~%/?=&#+:,-]{0,150})?$/;
const SITES = ["calendar", "mail", "maps", "news", "weather"];

ACTIONS.OPEN_URL = {
  takesArgs: true,
  parse(body) {
    const url = body.trim();
    if (url.length > 200 || !URL_PATTERN.test(url) || url.split("?", 1)[0].includes("..")) return null;
    return url;
  },
};
ACTIONS.SEARCH_WEB = { takesArgs: true, parse: (body) => plainText(body) };
ACTIONS.OPEN_SITE = { takesArgs: true, parse: (body) => (SITES.includes(body.trim()) ? body.trim() : null) };
ACTIONS.GET_TAB = { takesArgs: false, timeoutMs: 15_000, parse: noArgs };

ACTIONS.PLAY_MEDIA = { takesArgs: false, parse: noArgs };
ACTIONS.PAUSE_MEDIA = { takesArgs: false, parse: noArgs };
ACTIONS.NEXT_TRACK = { takesArgs: false, parse: noArgs };
ACTIONS.PREVIOUS_TRACK = { takesArgs: false, parse: noArgs };
ACTIONS.PLAY_PLAYLIST = { takesArgs: true, parse: (body) => plainText(body, SHORT_NAME) };
ACTIONS.GET_NOW_PLAYING = { takesArgs: false, parse: noArgs };

const PHONE = /^\+?[0-9]{6,15}$/;
const EMAIL = /^[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,120}\.[A-Za-z]{2,24}$/;
const isHandle = (value: string): boolean => PHONE.test(value) || EMAIL.test(value);

ACTIONS.FIND_CONTACT = { takesArgs: true, timeoutMs: SLOW_CALENDAR_MS, parse: (body) => plainText(body) };

ACTIONS.SEND_MESSAGE = {
  takesArgs: true,
  needsConfirm: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 2);
    if (!parts) return null;
    const who = isHandle(parts[0]) ? parts[0] : plainText(parts[0]);
    const text = plainText(parts[1]);
    return who && text ? `${who} | ${text}` : null;
  },
};

ACTIONS.COUNT_UNREAD_MAIL = { takesArgs: false, timeoutMs: SLOW_CALENDAR_MS, parse: noArgs };
ACTIONS.LIST_MAIL = { takesArgs: false, timeoutMs: SLOW_CALENDAR_MS, parse: noArgs };

ACTIONS.DRAFT_MAIL = {
  takesArgs: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 3);
    if (!parts || !EMAIL.test(parts[0])) return null;
    const subject = plainText(parts[1]);
    const text = plainText(parts[2]);
    return subject && text ? `${parts[0]} | ${subject} | ${text}` : null;
  },
};

ACTIONS.START_CALL = {
  takesArgs: true,
  needsConfirm: true,
  parse: (body) => (isHandle(body.trim()) ? body.trim() : null),
};

const FOLDERS = ["desktop", "documents", "downloads", "pictures", "music", "movies", "home"];
const folderName = (body: string): string | null => (FOLDERS.includes(body.trim()) ? body.trim() : null);

ACTIONS.COMPLETE_REMINDER = { takesArgs: true, timeoutMs: SLOW_CALENDAR_MS, parse: (body) => plainText(body) };
ACTIONS.SET_REMINDER_DUE = {
  takesArgs: true,
  parse(body) {
    const parts = splitFields(body, 2);
    if (!parts) return null;
    const text = plainText(parts[0]);
    if (!text || !isoTime(parts[1])) return null;
    return `${text} | ${parts[1]}`;
  },
};

ACTIONS.QUIT_APP = { takesArgs: true, parse: (body) => plainText(body, SHORT_NAME) };
ACTIONS.HIDE_APP = { takesArgs: true, parse: (body) => plainText(body, SHORT_NAME) };
ACTIONS.GET_CLIPBOARD = { takesArgs: false, parse: noArgs };
ACTIONS.SET_CLIPBOARD = { takesArgs: true, parse: (body) => plainText(body) };
ACTIONS.OPEN_FOLDER = { takesArgs: true, parse: folderName };
ACTIONS.LIST_RECENT_FILES = { takesArgs: true, parse: folderName };
ACTIONS.GET_DISK = { takesArgs: false, parse: noArgs };

ACTIONS.LIST_CALENDARS = { takesArgs: false, timeoutMs: SLOW_CALENDAR_MS, parse: noArgs };
ACTIONS.SET_DEFAULT_CALENDAR = { takesArgs: true, timeoutMs: SLOW_CALENDAR_MS, parse: (body) => plainText(body, SHORT_NAME) };
ACTIONS.CLEAR_DEFAULT_CALENDAR = { takesArgs: false, parse: noArgs };

ACTIONS.SET_ALLDAY_EVENT = {
  takesArgs: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 2);
    if (!parts) return null;
    const title = plainText(parts[0]);
    if (!title || parts[1].length !== 10 || !isoTime(`${parts[1]}T00:00:00`)) return null;
    return `${title} | ${parts[1]}`;
  },
};

const REPEATS = ["daily", "weekly", "monthly", "yearly"];

ACTIONS.SET_REPEATING_EVENT = {
  takesArgs: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 5);
    if (!parts) return null;
    const [title, start, end, alertRaw, repeat] = parts;
    if (!plainText(title) || !isoTime(start) || !isoTime(end) || start >= end) return null;
    const alert = wholeNumber(alertRaw, 0, 1440);
    if (alert === null || !REPEATS.includes(repeat)) return null;
    return `${title} | ${start} | ${end} | ${alert} | ${repeat}`;
  },
};

ACTIONS.SET_EVENT_LOCATION = {
  takesArgs: true,
  timeoutMs: SLOW_CALENDAR_MS,
  parse(body) {
    const parts = splitFields(body, 3);
    if (!parts) return null;
    const [title, start, place] = parts;
    if (!plainText(title) || !isoTime(start) || !plainText(place)) return null;
    return `${title} | ${start} | ${place}`;
  },
};

ACTIONS.DELETE_REMINDER = { takesArgs: true, timeoutMs: SLOW_CALENDAR_MS, parse: (body) => plainText(body) };
ACTIONS.CHECK_PERMISSIONS = { takesArgs: false, timeoutMs: 60_000, parse: noArgs };
