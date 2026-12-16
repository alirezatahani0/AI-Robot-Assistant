// What Eve is told about the Mac commands. Keep this beside executor.actions.ts.

export const MAC_SYNTAX: string[] = [
  "OPEN_CALENDAR",
  "OPEN_NOTES",
  "OPEN_APP <name>",
  "SET_REMINDER <text>",
  "SET_CALENDAR_EVENT <title> | <start> | <end> | <alert_minutes>",
  "DELETE_CALENDAR_EVENT <title> | <start>",
  "LIST_CALENDAR_EVENTS <start> | <end>",
  "NEXT_CALENDAR_EVENT",
];

export const MAC_RULES: string[] = [
  "To answer what is on the calendar, use LIST_CALENDAR_EVENTS with local start and end times (for today use 00:00:00 to the next day's 00:00:00). For when the next meeting or event is, use NEXT_CALENDAR_EVENT. Read the returned status aloud in a short natural sentence, in the user's language. It can take several seconds, so say you are checking first.",
];
