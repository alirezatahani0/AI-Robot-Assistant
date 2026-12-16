// Short lines Eve says without asking the model: greetings, status, errors, and fillers for the wait.
// Run `npm run phrases` to turn them into audio files in server/assets/phrases.

export type Lang = "en" | "fa";

export const LANGS: Lang[] = ["en", "fa"];

export const CATEGORIES = [
  "welcome",
  "connected",
  "wifi_connected",
  "wifi_lost",
  "server_lost",
  "thinking",
  "busy",
  "ack",
  "didnt_hear",
  "error_generic",
  "error_api",
  "error_no_internet",
  "mac_offline",
  "sleep",
] as const;

export type Category = (typeof CATEGORIES)[number];

export const PHRASES: Record<Category, Record<Lang, string[]>> = {
  welcome: {
    en: ["Hi, I'm Eve. Ready when you are.", "Hello! Eve here. Touch me when you want to talk.", "Good to see you. Let's get going."],
    fa: ["سلام، من ایو هستم. هر وقت آماده بودی بگو.", "سلام! ایو اینجاست. برای حرف زدن، روی پد لمسی بزن."],
  },
  connected: {
    en: ["I'm back online.", "Connected. All good.", "And we're live again."],
    fa: ["دوباره آنلاین شدم.", "وصل شدم. همه چیز خوبه."],
  },
  wifi_connected: {
    en: ["Wi-Fi connected.", "I'm on the network now."],
    fa: ["به وای‌فای وصل شدم.", "الان روی شبکه هستم."],
  },
  wifi_lost: {
    en: ["I lost the Wi-Fi. Trying again.", "The Wi-Fi dropped. Give me a moment."],
    fa: ["وای‌فای قطع شد. دوباره تلاش می‌کنم.", "وای‌فای رفت. یه لحظه صبر کن."],
  },
  server_lost: {
    en: ["I can't reach my brain right now. I'll keep trying.", "I lost the link to the server. Trying again."],
    fa: ["الان به مغزم دسترسی ندارم. دوباره تلاش می‌کنم.", "ارتباطم با سرور قطع شد. دوباره امتحان می‌کنم."],
  },
  thinking: {
    en: ["Hmm...", "Let me see...", "One moment.", "Let me think.", "Good question...", "Okay, checking.", "Mm-hm, give me a second.", "Hang on, I'm on it."],
    fa: ["هوم...", "ببینم...", "یه لحظه.", "بذار فکر کنم.", "سؤال خوبیه...", "باشه، دارم چک می‌کنم.", "یه ثانیه صبر کن."],
  },
  busy: {
    en: ["I'm still thinking, hold on.", "Almost there."],
    fa: ["هنوز دارم فکر می‌کنم، یه لحظه.", "تقریباً تموم شد."],
  },
  ack: {
    en: ["Done.", "Okay!", "Got it.", "Sure thing."],
    fa: ["انجام شد.", "باشه!", "فهمیدم.", "حتماً."],
  },
  didnt_hear: {
    en: ["I didn't catch that. Touch me and try again.", "Sorry, I didn't hear anything. Try once more."],
    fa: ["متوجه نشدم. دوباره روی پد لمسی بزن و بگو.", "ببخشید، چیزی نشنیدم. یه بار دیگه امتحان کن."],
  },
  error_generic: {
    en: ["Oops, something went wrong. Please try again.", "That didn't work. Try again in a moment."],
    fa: ["ای وای، یه مشکلی پیش اومد. لطفاً دوباره امتحان کن.", "نشد. یه کم دیگه دوباره امتحان کن."],
  },
  error_api: {
    en: ["My thinking service isn't answering. Give me a moment.", "I can't get an answer right now. Try again soon."],
    fa: ["سرویس فکر کردنم جواب نمی‌ده. یه لحظه صبر کن.", "الان جوابی نمی‌گیرم. کمی بعد دوباره امتحان کن."],
  },
  error_no_internet: {
    en: ["I can't reach the internet.", "No internet right now. I'll keep checking."],
    fa: ["به اینترنت دسترسی ندارم.", "الان اینترنت ندارم. دوباره چک می‌کنم."],
  },
  mac_offline: {
    en: ["I can't reach your Mac helper right now.", "The Mac helper is offline. Start it and ask again."],
    fa: ["الان به دستیار مک دسترسی ندارم.", "دستیار مک آفلاینه. روشنش کن و دوباره بگو."],
  },
  sleep: {
    en: ["Going to sleep. Touch me when you need me.", "Nap time. Touch me to wake me up."],
    fa: ["می‌رم بخوابم. هر وقت لازم شدم، روی پد لمسی بزن.", "وقت خوابه. برای بیدار کردنم، روی پد لمسی بزن."],
  },
};

export type PhraseSpec = { id: string; category: Category; lang: Lang; text: string };

/** Every phrase with a stable id like thinking_3. */
export function allPhrases(): PhraseSpec[] {
  const out: PhraseSpec[] = [];
  for (const category of CATEGORIES) {
    for (const lang of LANGS) {
      PHRASES[category][lang].forEach((text, index) => {
        out.push({ id: `${category}_${index + 1}`, category, lang, text });
      });
    }
  }
  return out;
}

/** Arabic-script text is treated as Farsi, anything else as English. */
export function languageOf(text: string | null | undefined): Lang {
  return text && /[\u0600-\u06FF]/.test(text) ? "fa" : "en";
}
