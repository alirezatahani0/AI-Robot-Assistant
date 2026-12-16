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
  "RUN_SHORTCUT <name>",
  "LIST_SHORTCUTS",
  "SET_FOCUS <on|off>",
  "START_TIMER <seconds> | <label>",
  "CANCEL_TIMER <label>",
  "LIST_TIMERS",
];

export const MAC_RULES: string[] = [
  "To answer what is on the calendar, use LIST_CALENDAR_EVENTS with local start and end times (for today use 00:00:00 to the next day's 00:00:00). For when the next meeting or event is, use NEXT_CALENDAR_EVENT. Read the returned status aloud in a short natural sentence, in the user's language. It can take several seconds, so say you are checking first.",
  "To run one of the user's Shortcuts, call RUN_SHORTCUT with its exact name. If you are unsure of the name, call LIST_SHORTCUTS first.",
  "For Do Not Disturb or Focus, call SET_FOCUS on or SET_FOCUS off.",
  "For a timer, convert the spoken time to whole seconds and give it a short label, for example START_TIMER 600 | Tea. Use CANCEL_TIMER with the label to stop one, and LIST_TIMERS to say what is running. A Pomodoro is a 1500 second timer labelled Pomodoro.",
];
