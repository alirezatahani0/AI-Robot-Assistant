#!/usr/bin/env python3
"""Builds the EVE user guide: docs/guide/eve-user-guide.html, then a PDF with headless Chrome.

Usage: python3 docs/guide/build.py
Output: docs/EVE-User-Guide.pdf
"""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HTML = HERE / "eve-user-guide.html"
PDF = HERE.parent / "EVE-User-Guide.pdf"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# --------------------------------------------------------------------------------------
# Eve the mascot
# --------------------------------------------------------------------------------------

_uid = 0


def robot(expr="idle", size=120, body=True):
    """Eve as an inline SVG. expr: idle, listen, think, speak, sleep, party, oops."""
    global _uid
    _uid += 1
    u = f"r{_uid}"
    eyes = {
        "idle": '<ellipse cx="74" cy="98" rx="13" ry="17" fill="#7dd3fc"/><ellipse cx="126" cy="98" rx="13" ry="17" fill="#7dd3fc"/>'
        '<circle cx="77" cy="102" r="6" fill="#0b1230"/><circle cx="129" cy="102" r="6" fill="#0b1230"/>'
        '<circle cx="72" cy="94" r="3" fill="#fff"/><circle cx="124" cy="94" r="3" fill="#fff"/>',
        "listen": '<ellipse cx="72" cy="96" rx="16" ry="21" fill="#a7f3d0"/><ellipse cx="128" cy="96" rx="16" ry="21" fill="#a7f3d0"/>'
        '<circle cx="72" cy="98" r="8" fill="#0b1230"/><circle cx="128" cy="98" r="8" fill="#0b1230"/>'
        '<circle cx="68" cy="90" r="3.5" fill="#fff"/><circle cx="124" cy="90" r="3.5" fill="#fff"/>',
        "think": '<ellipse cx="74" cy="98" rx="13" ry="17" fill="#fde68a"/><ellipse cx="126" cy="98" rx="13" ry="17" fill="#fde68a"/>'
        '<circle cx="80" cy="90" r="6" fill="#0b1230"/><circle cx="132" cy="90" r="6" fill="#0b1230"/>'
        '<circle cx="77" cy="86" r="2.5" fill="#fff"/><circle cx="129" cy="86" r="2.5" fill="#fff"/>',
        "speak": '<path d="M58 104 Q74 80 90 104" stroke="#7dd3fc" stroke-width="9" fill="none" stroke-linecap="round"/>'
        '<path d="M110 104 Q126 80 142 104" stroke="#7dd3fc" stroke-width="9" fill="none" stroke-linecap="round"/>',
        "sleep": '<path d="M58 100 Q74 112 90 100" stroke="#93c5fd" stroke-width="8" fill="none" stroke-linecap="round"/>'
        '<path d="M110 100 Q126 112 142 100" stroke="#93c5fd" stroke-width="8" fill="none" stroke-linecap="round"/>',
        "party": '<path d="M74 80 l4 11 12 1 -9 8 3 12 -10 -7 -10 7 3 -12 -9 -8 12 -1z" fill="#fbbf24"/>'
        '<path d="M126 80 l4 11 12 1 -9 8 3 12 -10 -7 -10 7 3 -12 -9 -8 12 -1z" fill="#fbbf24"/>',
        "oops": '<path d="M62 86 L86 110 M86 86 L62 110" stroke="#fda4af" stroke-width="8" stroke-linecap="round"/>'
        '<path d="M114 86 L138 110 M138 86 L114 110" stroke="#fda4af" stroke-width="8" stroke-linecap="round"/>',
    }[expr]
    mouth = {
        "idle": '<path d="M88 134 Q100 142 112 134" stroke="#7dd3fc" stroke-width="5" fill="none" stroke-linecap="round"/>',
        "listen": '<ellipse cx="100" cy="136" rx="6" ry="5" fill="#a7f3d0"/>',
        "think": '<path d="M90 137 L110 135" stroke="#fde68a" stroke-width="5" stroke-linecap="round"/>',
        "speak": '<ellipse cx="100" cy="136" rx="13" ry="9" fill="#0b1230" stroke="#7dd3fc" stroke-width="4"/>',
        "sleep": '<ellipse cx="100" cy="137" rx="5" ry="4" fill="#93c5fd"/>',
        "party": '<path d="M84 130 Q100 150 116 130 Z" fill="#fb7185"/>',
        "oops": '<path d="M88 140 Q100 130 112 140" stroke="#fda4af" stroke-width="5" fill="none" stroke-linecap="round"/>',
    }[expr]
    extra = {
        "listen": '<path d="M12 90 q-8 14 0 28 M4 82 q-14 22 0 44" stroke="#34d399" stroke-width="4" fill="none" stroke-linecap="round"/>'
        '<path d="M188 90 q8 14 0 28 M196 82 q14 22 0 44" stroke="#34d399" stroke-width="4" fill="none" stroke-linecap="round"/>',
        "think": '<circle cx="150" cy="22" r="4" fill="#fbbf24"/><circle cx="166" cy="12" r="5.5" fill="#fbbf24"/><circle cx="186" cy="4" r="7" fill="#fbbf24"/>',
        "speak": '<path d="M186 100 q10 8 0 18 M194 92 q18 17 0 34" stroke="#3b82f6" stroke-width="4" fill="none" stroke-linecap="round"/>',
        "sleep": '<text x="150" y="40" font-size="26" font-weight="800" fill="#93c5fd" font-family="Avenir Next, Helvetica">z</text>'
        '<text x="168" y="22" font-size="20" font-weight="800" fill="#93c5fd" font-family="Avenir Next, Helvetica">z</text>',
        "party": '<circle cx="20" cy="40" r="4" fill="#fb7185"/><circle cx="184" cy="52" r="4" fill="#34d399"/><circle cx="176" cy="20" r="3" fill="#fbbf24"/>'
        '<rect x="8" y="64" width="9" height="4" rx="2" fill="#8b5cf6" transform="rotate(-30 12 66)"/><rect x="182" y="82" width="9" height="4" rx="2" fill="#fb7185" transform="rotate(25 186 84)"/>',
        "oops": '<path d="M150 20 q8 -10 16 0 q-8 6 -16 0z" fill="#fb7185"/>',
    }.get(expr, "")
    base = (
        '<rect x="62" y="176" width="76" height="26" rx="12" fill="#1e2a55"/><rect x="48" y="198" width="104" height="12" rx="6" fill="#0f1b3d"/>'
        if body
        else ""
    )
    h = 214 if body else 182
    return f"""<svg class="robot" width="{size}" viewBox="0 0 200 {h}" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="{u}h" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2b3f86"/><stop offset="1" stop-color="#101c44"/></linearGradient>
<radialGradient id="{u}s" cx=".5" cy=".4" r=".7"><stop offset="0" stop-color="#16225a"/><stop offset="1" stop-color="#080d24"/></radialGradient></defs>
<line x1="100" y1="12" x2="100" y2="36" stroke="#8aa0e6" stroke-width="5" stroke-linecap="round"/><circle cx="100" cy="9" r="7" fill="#fb7185"/>
{base}
<rect x="18" y="34" width="164" height="142" rx="38" fill="url(#{u}h)" stroke="#4b63b8" stroke-width="3"/>
<circle cx="18" cy="106" r="9" fill="#4b63b8"/><circle cx="182" cy="106" r="9" fill="#4b63b8"/>
<rect x="36" y="52" width="128" height="98" rx="26" fill="url(#{u}s)" stroke="#3b82f6" stroke-opacity=".5" stroke-width="2"/>
{eyes}{mouth}
<rect x="80" y="158" width="40" height="10" rx="5" fill="#34d399"/><rect x="80" y="158" width="40" height="10" rx="5" fill="none" stroke="#a7f3d0" stroke-width="2" opacity=".7"/>
{extra}
</svg>"""


def mini():
    return '<svg class="mini" viewBox="0 0 40 40"><circle cx="20" cy="20" r="19" fill="#1e2a55"/><rect x="8" y="10" width="24" height="19" rx="7" fill="#080d24" stroke="#3b82f6" stroke-width="1.5"/><circle cx="15" cy="19" r="3.4" fill="#7dd3fc"/><circle cx="25" cy="19" r="3.4" fill="#7dd3fc"/><path d="M16 25 Q20 28 24 25" stroke="#7dd3fc" stroke-width="1.6" fill="none" stroke-linecap="round"/><circle cx="20" cy="6" r="2.4" fill="#fb7185"/></svg>'


# --------------------------------------------------------------------------------------
# Building blocks
# --------------------------------------------------------------------------------------

CHAPTERS = []


def chapter(num, title, tagline, expr, color):
    CHAPTERS.append((num, title, tagline, color))
    return f"""
<section class="chapter" id="ch{num}" style="--c:{color}">
<header class="chead"><div class="cnum">{num:02d}</div><div class="ctext"><h1>{title}</h1><p>{tagline}</p></div><div class="cbot">{robot(expr, 104)}</div></header>
"""


def end():
    return "</section>"


def h2(text):
    return f"<h2>{text}</h2>"


def h3(text):
    return f"<h3>{text}</h3>"


def p(text):
    return f"<p>{text}</p>"


def chat(*turns):
    out = ['<div class="chat">']
    for who, text in turns:
        rtl = " fa" if who.endswith("-fa") else ""
        d = ' dir="rtl"' if rtl else ""
        if who.startswith("you"):
            out.append(f'<div class="b you{rtl}"{d}>{text}</div>')
        else:
            out.append(f'<div class="row"><svg class="av"><use href="#mini"/></svg><div class="b eve{rtl}"{d}>{text}</div></div>')
    out.append("</div>")
    return "".join(out)


def callout(kind, title, text):
    icons = {"tip": "💡", "warn": "🛑", "fun": "🎉", "nerd": "🤓", "safe": "🔐"}
    return f'<div class="callout {kind}"><div class="ci">{icons[kind]}</div><div><strong>{title}</strong><br>{text}</div></div>'


def table(headers, rows, cls=""):
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<table class="{cls}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def code(text):
    return f"<code>{text}</code>"


def cards(items, cols=2):
    inner = "".join(
        f'<div class="card" style="--cc:{color}"><div class="ct">{icon} {title}</div><div class="cb">{body}</div></div>'
        for icon, title, body, color in items
    )
    return f'<div class="cards c{cols}">{inner}</div>'


def say(text):
    return f'<span class="say">“{text}”</span>'


def steps(items):
    return '<ol class="steps">' + "".join(f"<li>{i}</li>" for i in items) + "</ol>"


# --------------------------------------------------------------------------------------
# Content
# --------------------------------------------------------------------------------------

def cover():
    return f"""
<section class="cover">
  <div class="stars"></div>
  <div class="cover-robot">{robot("party", 300)}</div>
  <div class="cover-text">
    <div class="kicker">THE OFFICIAL OWNER'S MANUAL</div>
    <h1>EVE</h1>
    <div class="sub">Your desk robot. She listens, she talks,<br>she runs your Mac, and she cheers for every “no”.</div>
    <div class="badges"><span>Touch to talk</span><span>Speaks Farsi &amp; English</span><span>Sales coach</span><span>Mac assistant</span></div>
  </div>
  <div class="cover-foot">User guide · for humans · robots may read it too</div>
</section>
"""


def toc():
    rows = "".join(
        f'<a class="tocrow" href="#ch{n}" style="--c:{c}"><span class="tn">{n:02d}</span><span class="tt"><b>{t}</b><i>{tag}</i></span></a>'
        for n, t, tag, c in CHAPTERS
    )
    return f"""
<section class="tocpage">
<h1 class="toch">What's inside</h1>
<p class="tocintro">Ten short chapters. Read them in order, or skip to the fun one. Eve will not judge. (Eve will judge a little.)</p>
<div class="toc">{rows}</div>
</section>
"""


def ch1():
    s = chapter(1, "Meet EVE", "A small robot with big opinions and zero interest in your passwords.", "idle", "#3b82f6")
    s += p(
        "EVE lives on your desk. Touch her pad, say what you want, and she answers out loud. "
        "She can chat, keep you company, coach your sales calls, and, with the Eve Mac app installed, "
        "run things on your Mac for you: calendar, reminders, notes, timers, music and more."
    )
    s += cards(
        [
            ("👀", "Her face", "Shows what she is up to: waiting, listening, thinking, speaking.", "#3b82f6"),
            ("👂", "Her ears", "Listen only after you touch her. No wake word, no eavesdropping.", "#10b981"),
            ("🔊", "Her voice", "Talks back in your language: English, Farsi, and more.", "#fb7185"),
            ("☝️", "Her touch pad", "One tap starts one conversation. The only button she has.", "#f59e0b"),
        ],
        2,
    )
    s += callout("fun", "Is she always listening?", "No. EVE is touch to talk. She only listens after you tap her pad, and she stops when she has answered. No secret meetings with your fridge.")
    s += callout("tip", "She speaks your language", "Talk to her in English and she answers in English. Talk in Farsi and she switches too. There is nothing to set up.")
    s += h2("What you can do with her")
    s += table(
        ["", "Chapter"],
        [
            ["Chat, ask questions, get answers with attitude", "3: Talking to EVE"],
            ["Change her mood: funnier, calmer, blunter", "4: Personality"],
            ["Run your Mac: calendar, reminders, notes, timers, music, messages", "5: Mac commands"],
            ["Practice sales calls, track deals, collect XP for every “no”", "6: Sales sidekick"],
            ["Get a heads-up before meetings", "7: Eve speaks first"],
        ],
    )
    s += end()
    return s


def ch2():
    s = chapter(2, "Install the Eve Mac app", "Ten minutes, one time. After that, Eve can use your Mac.", "sleep", "#10b981")
    s += p(
        "The <b>Eve Mac app</b> (it is called <b>Eve Executor</b>) is what lets Eve do things on your Mac when you ask. "
        "Without it Eve still chats with you, but she cannot open your calendar or set a timer. It is a small app you install once and leave running."
    )
    s += h2("Before you start")
    s += table(
        ["You need", "Details"],
        [
            ["A Mac with macOS 12 or newer", "Apple menu → About This Mac if you are not sure"],
            ["The file <b>Eve-Executor.zip</b>", "Sent to you with your Eve"],
            ["Your two Eve details", "A <b>Server</b> address (starts with wss://) and a <b>Token</b> (a long secret code). Both are on your Eve setup card"],
            ["Python from python.org", "A free one-time install. Step 1 below"],
        ],
    )
    s += h2("Step by step")
    s += steps(
        [
            "<b>Install Python (once).</b> Go to <b>python.org/downloads/macos</b>, download the latest installer, open it and click Continue until it finishes. If you have installed Python before, skip this.",
            "<b>Unzip the app.</b> Double-click <b>Eve-Executor.zip</b>. You get an app called <b>Eve Executor</b>.",
            "<b>Move it to Applications.</b> Drag <b>Eve Executor</b> into your <b>Applications</b> folder.",
            "<b>Open it the first time.</b> Right-click (or Control-click) the app, choose <b>Open</b>, then click <b>Open</b> again. This one-time step tells macOS you trust it. After that you can open it normally.",
            "<b>Enter your Eve details.</b> In the window, type your <b>Server</b> address and your <b>Token</b>, then click <b>Save</b>. The token is hidden by dots. Click <b>Show token</b> if you want to check it.",
            "<b>Click Start.</b> The badge at the top turns green and says <b>Connected</b>. That is it. Eve can now use your Mac.",
        ]
    )
    s += callout("tip", "Say hi to check", "Touch Eve and say <i>“What time is it?”</i> If she answers with the right time, the Mac app and Eve are talking to each other.")
    s += h2("Say yes when macOS asks")
    s += p("The first time Eve uses an app, macOS asks if Eve Executor may control it. This is normal, and it is the reason your Mac stays safe. Click <b>OK</b> or <b>Allow</b> each time.")
    s += table(
        ["When you first ask Eve about…", "macOS asks about"],
        [
            ["Calendar, reminders, notes, mail, music", "Controlling that app (Automation)"],
            ["Contacts, messages, FaceTime", "Contacts, and controlling Messages"],
            ["Locking the screen", "Accessibility"],
            ["Taking a screenshot", "Screen Recording"],
        ],
    )
    s += p("Missed one? Say <i>“Check my Mac permissions”</i>. Eve tells you what is allowed, what is blocked, and where to fix it in <b>System Settings → Privacy &amp; Security</b>.")
    s += h2("Keep it running, start it automatically")
    s += steps(
        [
            "Leave the Eve Executor window open, or minimize it. If you quit it, Eve loses her Mac powers until you start it again.",
            "To have it open by itself: <b>System Settings → General → Login Items</b>, click <b>+</b>, pick <b>Eve Executor</b>.",
            "After a restart, open the app and click <b>Start</b> if the badge does not say Connected.",
        ]
    )
    s += callout("warn", "Badge says “Error” or “Reconnecting”?", "Check that your Mac is on the internet and that the Server and Token match your setup card exactly (a missing letter is enough). Click <b>Stop</b>, fix it, click <b>Save</b>, then <b>Start</b>. Still stuck? Ask the person who set up your Eve.")
    s += end()
    return s


def ch3():
    s = chapter(3, "Talking to EVE", "Touch. Talk. Wait for the “hmm”. Enjoy the sass.", "listen", "#8b5cf6")
    s += h2("One touch, one conversation")
    s += (
        '<div class="faces">'
        f'<div><div class="fc">{robot("idle", 66, False)}</div><b>1. Idle</b><span>Waiting for your tap</span></div>'
        f'<div><div class="fc">{robot("listen", 66, False)}</div><b>2. Listening</b><span>Speak now</span></div>'
        f'<div><div class="fc">{robot("think", 66, False)}</div><b>3. Thinking</b><span>“Hmm… let me see…”</span></div>'
        f'<div><div class="fc">{robot("speak", 66, False)}</div><b>4. Speaking</b><span>Answers out loud</span></div>'
        f'<div><div class="fc">{robot("sleep", 66, False)}</div><b>5. Idle again</b><span>Tap for the next turn</span></div>'
        "</div>"
    )
    s += steps(
        [
            "Tap the pad. The face switches to <b>listening</b>.",
            "Say what you want. Stop talking when you are done. She notices the silence.",
            "While she thinks she may say a filler like <i>“Let me see…”</i>. Then she answers, in the language you used.",
            "Tap again for the next turn. Each tap starts fresh, but she remembers important things you told her (Chapter 6).",
        ]
    )
    s += h2("Examples")
    s += chat(("you", "What's the capital of Australia?"), ("eve", "Canberra. Not Sydney. Everyone says Sydney. Sydney knows what it did."))
    s += chat(
        ("you-fa", "ایو، یه جوک بگو."),
        ("eve-fa", "باشه! یه ربات می‌ره پیش دکتر. دکتر می‌گه: چی شده؟ ربات می‌گه: حس می‌کنم یه پیچ کم دارم."),
    )
    s += callout("tip", "Pro tip", "Wait for the listening face before you talk. During the thinking face she is busy having thoughts.")
    s += h2("When something goes quiet")
    s += table(
        ["What happens", "What Eve says"],
        [
            ["You tap and say nothing for about 8 seconds", "<i>“I didn't catch that. Touch me and try again.”</i>"],
            ["The internet is down", "<i>“I can't reach the internet.”</i>"],
            ["Anything else goes wrong", "<i>“Oops, something went wrong. Please try again.”</i>"],
        ],
    )
    s += end()
    return s


def ch4():
    s = chapter(4, "Personality", "Eight dials, four presets, one robot who will absolutely roast your slides.", "speak", "#f59e0b")
    s += p("Eve's character is a set of eight dials from 0 to 100. Change a dial and her next sentence changes with it. Just tell her.")
    traits = [
        ("Humor", "70", "Almost no jokes", "Playful, still short"),
        ("Directness", "85", "Soft and gentle", "Blunt and exact"),
        ("Warmth", "40", "Cool and reserved", "Openly kind"),
        ("Formality", "55", "Casual", "Very formal"),
        ("Energy", "50", "Calm and low-key", "High energy"),
        ("Patience", "45", "Cuts rambling short", "Never rushes you"),
        ("Curiosity", "60", "Answers only", "Asks a short question when useful"),
        ("Rudeness sensitivity", "80", "Ignores tone", "Stops if you are rude"),
    ]
    rows = ""
    for name, start, lo, hi in traits:
        rows += (
            f'<div class="trait"><div class="tname">{name}</div><div class="bar"><i style="width:{start}%"></i></div>'
            f'<div class="tval">{start}</div><div class="tlow">0 = {lo} &nbsp;·&nbsp; 100 = {hi}</div></div>'
        )
    s += f'<div class="traits"><div class="thead">The dials and how Eve starts out</div>{rows}</div>'
    s += h2("Change a dial by voice")
    s += chat(
        ("you", "Set humor to 95."),
        ("eve", "Humor is now 95. Brace yourself."),
        ("you", "Lower energy by 15."),
        ("eve", "Energy down to 35. Whispering enthusiasm."),
        ("you", "What is your personality?"),
        ("eve", "Funny, blunt, a bit chilly, calm. Basically a very small cat."),
    )
    s += table(
        ["Say", "What happens"],
        [
            [say("Set energy to 60") + " / " + say("Make warmth 80"), "Sets that dial to exactly that number"],
            [say("Raise humor by 10") + " / " + say("Lower energy by 15"), "Moves the dial from where it is now"],
            [say("What is your personality?"), "She describes herself"],
            [say("Reset your personality"), "Back to how she started"],
        ],
    )
    s += p("Everyday words work too: funny, jokes, strict, warm, formal.")
    s += h2("Four ready-made personalities")
    s += p("Say <i>“use the hype pack”</i> (or coach, deadpan, zen) and all eight dials move at once.")
    s += cards(
        [
            ("🏆", "Sales coach", "Direct, energetic, a little pushy. “Why have you not called them yet?”", "#3b82f6"),
            ("🎉", "Hype friend", "Loud, funny, always positive. Treats a coffee order like a championship.", "#fb7185"),
            ("😐", "Deadpan", "Dry and calm. Very funny in a flat way. Never smiles. Smiles inside.", "#64748b"),
            ("🧘", "Zen", "Slow, kind, patient. Would like you to unclench your jaw.", "#10b981"),
        ],
        2,
    )
    s += end()
    return s


def ch5():
    s = chapter(5, "Mac commands", "Eve has hands. They are your hands, remote controlled by her mouth.", "party", "#8b5cf6")
    s += p(
        "These need the Eve Mac app running (Chapter 2). Ask in ordinary words. Eve tells you what she is about to do, does it, and only celebrates <b>after</b> it worked. "
        "If something fails, say <i>“What did the Mac say?”</i> and she tells you what went wrong."
    )
    s += callout("safe", "The spoken “yes” rule", "Anything that can hurt or embarrass you needs a spoken yes first: <b>sending a message</b>, <b>starting a call</b>, and <b>deleting a calendar event</b>. Eve reads back what she is about to do, and nothing happens until you say yes. “No, cancel” works too.")

    s += h2("📅 Calendar")
    s += chat(
        ("you", "What's on my calendar today?"),
        ("eve", "Checking… You have standup at 9:30, a demo at 2, and “Dentist (ugh)” at 5."),
        ("you", "Move my demo to 3."),
        ("eve", "Done. Demo is now 3 to 4. Yes, I also feel better about the extra hour."),
    )
    s += table(
        ["Say", "She does"],
        [
            [say("When is my next meeting?"), "Reads the next event with day and time"],
            [say("What do I have tomorrow / this week?"), "Lists your events"],
            [say("Add lunch with Sam tomorrow at noon for an hour"), "Creates it with a 30 minute alert (or the alert you ask for)"],
            [say("Rename my 4 pm meeting to team sync"), "Renames it"],
            [say("Move my demo to 3"), "Reschedules it"],
            [say("Delete my lunch event tomorrow at noon"), "Reads it back, waits for your <b>yes</b>, then deletes"],
            [say("Find me 30 free minutes this week"), "Offers the first open slots"],
            [say("Add a daily standup at 9:30 for 15 minutes"), "Repeating events: daily, weekly, monthly, yearly"],
            [say("Add an all-day event Holiday on December 24th"), "All-day event"],
            [say("Which calendars do I have? Put new events in Work."), "Lists calendars, then remembers your favourite"],
            [say("Set the location of lunch to Cafe Roma"), "Adds the place to the event"],
        ],
    )
    s += callout("tip", "The first one is slow", "The very first calendar question after your Mac starts can take about 10 seconds. Eve says “checking” so you know she is not ignoring you.")

    s += h2("✅ Reminders and 📝 Notes")
    s += chat(
        ("you", "Remind me to call the bank tomorrow at 9:30."),
        ("eve", "Reminder set. I'll pretend I'm not judging how long that call has been pending."),
        ("you", "Make a note called Shopping saying milk, eggs and bread."),
        ("eve", "Note created. Say “add tea” any time and it joins the list."),
    )
    s += table(
        ["Say", "She does"],
        [
            [say("What are my open reminders?"), "Reads them out"],
            [say("Mark the call the bank reminder as done"), "Ticks it off"],
            [say("Delete the reminder buy tea"), "Removes it"],
            [say("Add tea to my Shopping note"), "Adds a line"],
            [say("Read me my Shopping note"), "Reads it aloud"],
            [say("Do I have any notes about shopping?"), "Searches your notes"],
        ],
    )

    s += h2("⏰ Timers, Shortcuts and Do Not Disturb")
    s += chat(
        ("you", "Set a timer for 20 minutes called tea."),
        ("eve", "Tea timer started. When it rings I will announce it like the Queen is arriving."),
    )
    s += table(
        ["Say", "She does"],
        [
            [say("Set a 25 minute Pomodoro"), "Starts a timer. When it ends you get a notification, a sound, and Eve says it out loud"],
            [say("What timers are running?"), "Lists them (up to 10 at a time)"],
            [say("Cancel the tea timer"), "Cancels it"],
            [say("Run my Track water shortcut"), "Runs any Shortcut from your Shortcuts app by name"],
            [say("What shortcuts do I have?"), "Names a few"],
            [say("Turn on Do Not Disturb"), "Works once you make two Shortcuts named <b>Eve Focus On</b> and <b>Eve Focus Off</b> (Set Focus → Do Not Disturb, on and off)"],
        ],
    )

    s += h2("🖥 Mac settings and status")
    s += table(
        ["Say", "She does"],
        [
            [say("Set the Mac volume to 30") + " / " + say("Mute my Mac"), "Volume from 0 to 100, mute and unmute"],
            [say("Turn on dark mode") + " / " + say("Switch dark mode"), "Sets or flips the appearance"],
            [say("Take a screenshot"), "Saves a picture on your Desktop called “Eve screenshot …”. Nothing is uploaded."],
            [say("How much battery do I have?"), "Percent and whether it is charging"],
            [say("How much disk space do I have?"), "Free and total space"],
            [say("Is my Wi‑Fi on?"), "On and connected"],
            [say("What time is it?") + " / " + say("What's the weather?"), "Local time; weather where you are"],
            [say("Turn off the display") + " / " + say("Lock my Mac"), "Sleeps the display; locks the Mac (try the lock one last)"],
        ],
    )

    s += h2("🌐 Web and 🎵 Music")
    s += chat(
        ("you", "Search the web for best desk plants."),
        ("eve", "Opened. Fair warning: the answer is always “a succulent”."),
        ("you", "Play my playlist Chill Mix."),
        ("eve", "Playing. Please do not dance at your desk. (Please do.)"),
    )
    s += table(
        ["Say", "She does"],
        [
            [say("Open maps") + " / mail / news / weather / calendar", "Opens that page or app"],
            [say("Open example dot com"), "Opens that website"],
            [say("What page do I have open?"), "Reads the title of your Safari or Chrome tab"],
            [say("Play some music") + " / " + say("Pause") + " / " + say("Next song"), "Controls the Music app"],
            [say("What's playing?"), "Song and artist"],
        ],
    )

    s += h2("💬 People: contacts, messages, mail, calls")
    s += chat(
        ("you", "Send a message to Sam saying running late."),
        ("eve", "To Sam: “running late”. Shall I send it? Say yes or cancel."),
        ("you", "Yes, send it."),
        ("eve", "Sent. Sam has been warned."),
    )
    s += table(
        ["Say", "She does"],
        [
            [say("What's Sam's number?"), "Reads the contact's name and number"],
            [say("How many unread emails do I have?"), "Gives you the count"],
            [say("Read my latest emails"), "Sender and subject for 5 emails (never the full message)"],
            [say("Draft an email to Sam about lunch"), "Opens a ready draft in Mail. <b>Eve never sends email for you.</b> You press send."],
            [say("Call Sam on FaceTime"), "Asks for a yes, then opens FaceTime"],
        ],
    )

    s += h2("🧰 Apps, clipboard, files and your morning")
    s += table(
        ["Say", "She does"],
        [
            [say("Open Safari") + " / " + say("Hide Safari") + " / " + say("Quit Safari"), "Opens, hides or quits that app"],
            [say("What's on my clipboard?"), "Reads the first sentence of what you last copied"],
            [say("Copy hello world to my clipboard"), "Puts it on the clipboard"],
            [say("Open my downloads folder"), "Opens it in Finder (Desktop, Documents, Downloads…)"],
            [say("What are my latest files on the desktop?"), "Names the 5 newest"],
            [say("Give me my morning briefing"), "The time, today's events, open reminders and the weather in one short speech"],
            [say("Check my Mac permissions"), "Tells you what macOS has allowed or blocked, and where to fix it"],
        ],
    )
    s += callout("nerd", "Not on the menu (yet)", "Screen brightness, Spotify (only the Music app for now), arranging windows, and the name of your Wi‑Fi network.")
    s += end()
    return s


def ch6():
    s = chapter(6, "Sales sidekick", "She cheers, she nags, she keeps score, and she remembers your boss's name.", "party", "#fb7185")
    s += p("Eve can switch into a <b>mode</b>: a drill, a mini-game, or a different attitude. Say <i>“What modes do you have?”</i> to hear them. Say <i>“Back to normal”</i> to stop.")
    s += h2("The modes (17, plus Normal)")
    s += table(
        ["Mode", "What happens", "Try saying"],
        [
            ["<b>Objection Dojo</b>", "She plays a buyer and throws one objection per round. Scores you out of 10. Five rounds, then XP.", say("Start objection dojo")],
            ["<b>Negotiation sparring</b>", "A tough buyer. She names the tactic you used well or missed.", say("Negotiation mode")],
            ["<b>Discovery trainer</b>", "You ask questions, she answers like a prospect. Weak question gets a mumble.", say("Discovery practice")],
            ["<b>Voicemail &amp; cold opener</b>", "Deliver a 20 second voicemail; get a tighter rewrite.", say("Voicemail practice")],
            ["<b>Win/loss debrief</b>", "Three questions after a deal, saved in your notes.", say("Debrief Acme")],
            ["<b>Micro-lesson</b>", "A 60 second lesson and a quiz. +10 XP if you nail it.", say("Teach me something")],
            ["<b>Prospect-speak</b>", "Translates “send me some info” into “goodbye”.", say("Translate: we'll circle back")],
            ["<b>Excuse detector</b>", "Calls out why you really have not made the call.", say("Excuse detector")],
            ["<b>Deal Oracle</b>", "A confident, silly prediction for any deal.", say("Oracle, will Acme close?")],
            ["<b>Wrong answers only</b>", "A game: funniest wrong pitch wins.", say("Wrong answers only")],
            ["<b>Guess the objection</b>", "What is the buyer really objecting to?", say("Guess the objection")],
            ["<b>Deal funeral</b>", "A short eulogy for every lost deal. Flowers optional.", say("Funeral for Globex")],
            ["<b>Boss battle</b>", "Fight a boss with a spoken HP bar.", say("Boss battle")],
            ["<b>Power Hour</b>", "A focused hour of calls. She nudges you every 10 minutes (Chapter 7).", say("Power hour")],
            ["<b>Breathing</b>", "A 60 second calming exercise before a big call.", say("Help me breathe")],
            ["<b>Pre-call prep</b>", "Three bullets and one question before you dial.", say("Prep me for the Acme call")],
            ["<b>Morning pump-up</b>", "A loud, short boost with the day ahead.", say("Pump me up")],
        ],
    )
    s += chat(
        ("you", "Start objection dojo."),
        ("eve", "I'm the CFO of a mid-size logistics company. Your product is too expensive. Go."),
        ("you", "It pays for itself in four months, and I can show you how."),
        ("eve", "7 out of 10. Good ROI line, but you skipped asking what “too expensive” means. Round two: “We already have a vendor.”"),
    )
    s += callout("fun", "She remembers the game", "Every tap starts a new conversation, but Eve keeps your round and score. Say “next round” and she knows where you were.")

    s += h2("Score, XP and levels")
    s += p("Everything you report becomes XP. <b>Every “no” earns XP too</b>, because a rejection means you made the call.")
    s += table(
        ["You say", "XP", "What happens"],
        [
            [say("I got a no from Globex."), "+10", "Cheers. A tiny parade."],
            [say("I booked a meeting!"), "+25", "Records a win."],
            [say("I closed Acme!"), "+100", "<b>Deal bell</b> rings after her reply, plus a fanfare if you reach a new level."],
            [say("What's my score?"), "", "Level, XP, wins, deals, rejections"],
        ],
    )
    s += table(
        ["Level", "2", "3", "4", "5", "6", "7"],
        [["XP needed", "50", "200", "450", "800", "1250", "1800"]],
        "levels",
    )

    s += h2("The sales notebook")
    s += chat(
        ("you", "Log for Acme: they want a demo next week."),
        ("eve", "Logged. Acme is officially a Thing."),
        ("you", "Battle card for Rival Corp: slow support, higher price."),
        ("eve", "Saved. Ask me “what do I say about Rival Corp” before your call."),
        ("you", "Acme is at proposal stage, twelve thousand."),
        ("eve", "Pipeline updated. If Acme goes quiet for a week I'll bring it up. Gently. Ish."),
    )
    s += table(
        ["Feature", "Say", "Good to know"],
        [
            ["<b>Memory</b>", say("Remember that my manager is Sam.") + " / " + say("Forget the manager thing."), "She uses what she knows naturally; she will not recite your life."],
            ["<b>Notes per customer</b>", say("What did I note for Acme?"), "Newest first."],
            ["<b>Battle cards</b>", say("What do I say about Rival Corp?"), "One card per competitor."],
            ["<b>Deals</b>", say("What deals are open?") + " / " + say("Which are stale?"), "Stages like demo, proposal, won, lost. Stale means a week with no contact."],
            ["<b>Anniversaries</b>", say("Acme anniversary is March 14."), "She mentions it the week before."],
            ["<b>Follow-up email</b>", say("Draft a follow-up to Sam."), "Opens a draft in Mail. You review and send."],
            ["<b>Sales math</b>", say("20 percent off 12,000 for 3 seats?"), "She says the numbers back and the formula in one line."],
            ["<b>Pitch styles</b>", say("Pitch me like I'm ten."), "Short, in the style you ask for."],
            ["<b>Time zones &amp; names</b>", say("What time is it in Tokyo?") + " / " + say("How do I say Nguyen?"), "She works it out and pronounces slowly."],
        ],
    )

    s += h2("The first touch of the day")
    s += chat(
        ("eve", "<i>(a short three-note tune)</i> Good morning! Today's buzzword is “synergy”. Use it once and see if anyone blinks. Today's challenge: ask one customer a question you have never asked before. +20 XP if you do it."),
    )
    s += p("She also counts down: <i>“Three days until Friday.”</i> On Friday she goes relaxed. On weekends she keeps work talk light unless you bring it up.")
    s += end()
    return s


def ch7():
    s = chapter(7, "Eve speaks first", "Sometimes she has something to say before you touch her. Rare, useful, never at 3 a.m.", "think", "#f97316")
    s += p("Most of the time Eve waits for a tap. A few things are worth interrupting for.")
    s += cards(
        [
            ("📅", "Meeting heads-up", "A soft chime and one sentence when a meeting starts in under 10 minutes. On from the start. Once per meeting.", "#3b82f6"),
            ("🔥", "Power Hour", "Say “power hour”. Every 10 minutes: “Ten minutes in. Make the next call.” After an hour she wraps up.", "#f97316"),
            ("🎂", "Anniversaries", "On the day itself, on weekdays from 9 to 5. Off until you turn on nudges.", "#fb7185"),
            ("🕸", "Quiet deals", "Once a day after 10:00, a nudge about deals you have not touched for a week. Off until you turn on nudges.", "#8b5cf6"),
        ],
        2,
    )
    s += chat(("eve", "<i>(chime)</i> Heads-up: “Demo with Acme” starts in 8 minutes. Water, deep breath, go."))
    s += h2("Turn alerts on and off")
    s += table(
        ["Say", "What changes"],
        [
            [say("Turn off meeting alerts."), "No more meeting heads-ups"],
            [say("Turn meeting alerts back on."), "They return"],
            [say("Turn on proactive nudges."), "Anniversary and quiet-deal nudges, plus a short hype line at most every 90 minutes, weekdays between 10 and 17"],
            [say("Turn off proactive nudges."), "Silence until you touch her"],
        ],
    )
    s += callout("nerd", "Good manners built in", "She waits until a conversation is over. If you tap at the same moment she wants to speak, your tap wins and the heads-up comes right after. A heads-up that could not be said within 10 minutes is dropped instead of spoken late.")
    s += end()
    return s


def ch8():
    s = chapter(8, "Sounds and volume", "Ding! Hmm… Oops. And how to make her quieter than your neighbours.", "speak", "#06b6d4")
    s += h2("Sounds you will hear")
    s += table(
        ["Sound", "When"],
        [
            ["🔔 Bell", "Every time you close a deal"],
            ["🎺 Level-up fanfare", "When you reach a new level"],
            ["🎶 Walk-on tune", "The first time you touch her each day"],
            ["🛎 Chime", "Just before she speaks first (a meeting heads-up or a Power Hour nudge)"],
            ["💬 Welcome", "When she comes online: “Hi, I'm Eve. Ready when you are.”"],
            ["🤔 Fillers", "“Hmm…”, “Let me see…”, “One moment.” while she thinks. In English or Farsi, to match you"],
            ["⚠️ Error lines", "“I didn't catch that”, “I can't reach the internet”, “Oops, something went wrong”"],
        ],
    )
    s += h2("Volume")
    s += chat(
        ("you", "Make yourself quieter."),
        ("eve", "Quieter. Can you hear me now? No? Perfect."),
        ("you", "Set your volume to 6."),
        ("eve", "Level 6."),
    )
    s += table(
        ["Say", "What happens"],
        [
            [say("Louder") + " / " + say("Quieter"), "A small step up or down. She remembers it"],
            [say("Volume 7"), "Jumps straight to a level from 1 to 10"],
            [say("How much have you used today?"), "She tells you how busy she has been"],
        ],
    )
    s += callout("tip", "Still too loud at level 1?", "Ask the person who set up your Eve to lower her base volume.")
    s += end()
    return s


def ch9():
    s = chapter(9, "When things go sideways", "A troubleshooting table with attitude.", "oops", "#ef4444")
    s += table(
        ["What you notice", "Try this"],
        [
            ["Eve does not react when you touch her", "Check she is plugged in and her face is on. Wait a moment: after a power cut she needs a minute to reconnect to Wi‑Fi."],
            ["She does not hear you", "Tap, wait for the listening face, then talk toward her."],
            ["“I didn't catch that”", "You were quiet for about 8 seconds. Tap again and speak right away."],
            ["She says she can't reach the internet", "Check your Wi‑Fi. She comes back by herself when it does."],
            ["She answered but a dial did not change", "Say the dial name, then the number, a bit slower: “Set humor to 80.”"],
            ["Mac commands do nothing", "Open <b>Eve Executor</b> and check the badge says <b>Connected</b>. If not, click <b>Start</b>."],
            ["“I can't reach your Mac helper”", "Same as above: the Eve Mac app is not running."],
            ["A Calendar, Notes or Messages command fails with a permission message", "Say “Check my Mac permissions”, then allow it in System Settings → Privacy &amp; Security."],
            ["Calendar answers take forever", "The very first one after a restart takes about 10 seconds. It is fast after that."],
            ["Do Not Disturb does nothing", "Create the two Shortcuts <b>Eve Focus On</b> and <b>Eve Focus Off</b> (see Chapter 5)."],
            ["She forgot which game round you were on", "Say “next round”, or tell her the round. She keeps the score."],
            ["No bell after “I closed Acme”", "The bell plays right after she finishes talking."],
            ["Voice too loud or too quiet", "Say “quieter” or “louder”, or “volume 5”."],
        ],
    )
    s += callout("fun", "If all else fails", "Unplug her, count to ten, plug her back in. It works on routers, it works on toasters, and it works on small emotional desk robots.")
    s += end()
    return s


def ch10():
    s = chapter(10, "Cheat sheet", "Cut it out. Stick it on the monitor. Eve has seen worse.", "idle", "#3b82f6")
    cols = [
        (
            "Basics",
            [
                "Tap the pad, wait for the face, talk",
                "“Set humor to 80”",
                "“Use the zen pack”",
                "“Louder” / “quieter” / “volume 7”",
                "“What is your personality?”",
                "“Reset your personality”",
                "“What did the Mac say?”",
            ],
        ),
        (
            "Day-to-day",
            [
                "“What's on my calendar today?”",
                "“When is my next meeting?”",
                "“Add lunch with Sam tomorrow at noon”",
                "“Remind me to call the bank at 9:30”",
                "“Set a 25 minute Pomodoro”",
                "“Make a note called Ideas…”",
                "“Give me my morning briefing”",
            ],
        ),
        (
            "Mac &amp; media",
            [
                "“Set the Mac volume to 30”",
                "“Turn on dark mode”",
                "“Take a screenshot”",
                "“How much battery do I have?”",
                "“Play my playlist Chill Mix”",
                "“Search the web for…”",
                "“Lock my Mac”",
            ],
        ),
        (
            "Sales sidekick",
            [
                "“Start objection dojo” / “back to normal”",
                "“I closed Acme!” (bell)",
                "“I got a no from Globex” (+10 XP)",
                "“Log for Acme: wants a demo”",
                "“What deals are open?”",
                "“Power hour”",
                "“What's my score?”",
            ],
        ),
    ]
    inner = ""
    for title, items in cols:
        inner += f'<div class="cs"><h4>{title}</h4><ul>' + "".join(f"<li>{i}</li>" for i in items) + "</ul></div>"
    s += f'<div class="cheat">{inner}</div>'
    s += h2("Safe words")
    s += table(
        ["Eve will always ask for a spoken “yes” before…", "She will never…"],
        [["sending a message, starting a call, deleting a calendar event", "send an email for you (she only prepares the draft), or upload your screenshots anywhere"]],
    )
    s += end()
    return s


def back_cover():
    return f"""
<section class="back">
  <div>{robot("sleep", 200)}</div>
  <h2>Touch me when you need me.</h2>
  <p>EVE · your desk robot · built with a lot of Wi‑Fi and a little sass.</p>
</section>
"""


CSS = """
@page { size: A4; margin: 16mm 15mm 20mm 15mm;
  @bottom-left { content: "EVE · User guide"; font: 600 8.5pt 'Avenir Next', Helvetica, sans-serif; color: #94a3b8; }
  @bottom-right { content: counter(page); font: 700 9pt 'Avenir Next', Helvetica, sans-serif; color: #64748b; } }
@page cover { margin: 0; @bottom-left { content: none; } @bottom-right { content: none; } }
@page back { margin: 0; @bottom-left { content: none; } @bottom-right { content: none; } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font: 10.2pt/1.5 'Avenir Next', 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #1e293b; }
code, pre { font-family: 'SF Mono', Menlo, Monaco, monospace; }
code { background: #eef2ff; color: #3730a3; padding: 1px 5px; border-radius: 5px; font-size: 8.8pt; }
pre { background: #0f1b3d; color: #dbeafe; padding: 10px 14px; border-radius: 12px; font-size: 8.6pt; line-height: 1.5; white-space: pre-wrap; margin: 10px 0; break-inside: avoid; }
p { margin: 6px 0 8px; }
b { color: #0f172a; }
.mini, .av { width: 30px; height: 30px; flex: none; }
svg.robot { display: block; }

/* cover */
.cover { page: cover; break-after: page; height: 297mm; width: 210mm; position: relative; overflow: hidden; color: #fff;
  background: radial-gradient(circle at 70% 25%, #2d4bb8 0%, #14235c 45%, #0a1030 100%); }
.stars { position: absolute; inset: 0; background-image: radial-gradient(#fff 1px, transparent 1.5px), radial-gradient(#9db8ff 1px, transparent 1.5px);
  background-size: 60px 60px, 97px 97px; background-position: 0 0, 30px 40px; opacity: .22; }
.cover-robot { position: absolute; top: 40mm; left: 0; right: 0; display: flex; justify-content: center; filter: drop-shadow(0 18px 40px rgba(59,130,246,.55)); }
.cover-text { position: absolute; left: 0; right: 0; top: 168mm; text-align: center; padding: 0 20mm; }
.kicker { letter-spacing: .35em; font-size: 9pt; font-weight: 700; color: #93c5fd; }
.cover h1 { font-size: 92pt; line-height: 1; margin: 6px 0 2px; letter-spacing: .08em; font-weight: 800; background: linear-gradient(90deg,#7dd3fc,#a7f3d0,#fde68a); -webkit-background-clip: text; color: transparent; }
.cover .sub { font-size: 14pt; line-height: 1.45; color: #dbeafe; margin-top: 6px; }
.badges { margin-top: 20px; display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; }
.badges span { background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.28); padding: 5px 12px; border-radius: 99px; font-size: 9pt; font-weight: 600; }
.cover-foot { position: absolute; bottom: 14mm; width: 100%; text-align: center; font-size: 9pt; color: #93c5fd; letter-spacing: .1em; }

/* toc */
.tocpage { break-after: page; }
.toch { font-size: 30pt; margin: 0 0 4px; color: #0f1b3d; }
.tocintro { color: #64748b; margin-bottom: 14px; }
.toc { display: grid; gap: 7px; }
.tocrow { display: flex; gap: 12px; align-items: center; text-decoration: none; color: inherit; padding: 8px 12px; border-radius: 14px; background: #f6f8fc; border-left: 7px solid var(--c); break-inside: avoid; }
.tn { font-weight: 800; font-size: 16pt; color: var(--c); width: 34px; }
.tt b { display: block; font-size: 11.5pt; }
.tt i { color: #64748b; font-style: normal; font-size: 9.2pt; }

/* chapters */
.chapter { break-before: page; }
.chead { display: flex; align-items: center; gap: 14px; background: linear-gradient(135deg, var(--c), #0f1b3d 170%); color: #fff; border-radius: 22px; padding: 14px 18px 8px; margin-bottom: 12px; position: relative; overflow: hidden; }
.cnum { font-size: 44pt; font-weight: 800; opacity: .35; line-height: 1; min-width: 76px; }
.ctext { flex: 1; }
.chead h1 { margin: 0; font-size: 22pt; line-height: 1.1; color: #fff; }
.chead p { margin: 4px 0 6px; color: rgba(255,255,255,.88); font-size: 10.6pt; }
.cbot { margin-bottom: -8px; }
h2 { font-size: 14pt; margin: 18px 0 6px; color: #0f1b3d; border-bottom: 3px solid color-mix(in srgb, var(--c) 40%, white); padding-bottom: 3px; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 12px 0 4px; break-after: avoid; }

/* tables */
table { width: 100%; border-collapse: separate; border-spacing: 0; margin: 8px 0 10px; font-size: 9.1pt; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden; }
th { background: #0f1b3d; color: #fff; text-align: left; padding: 6px 9px; font-size: 8.7pt; letter-spacing: .03em; }
td { padding: 5px 9px; vertical-align: top; border-top: 1px solid #edf1f7; }
tr:nth-child(even) td { background: #f8fafc; }
tr { break-inside: avoid; }
.say { color: #0b57d0; font-weight: 600; }
table.levels td, table.levels th { text-align: center; }

/* chat */
.chat { margin: 8px 0 10px; display: flex; flex-direction: column; gap: 5px; break-inside: avoid; }
.row { display: flex; gap: 7px; align-items: flex-end; }
.b { padding: 6px 11px; border-radius: 16px; max-width: 78%; font-size: 9.6pt; line-height: 1.4; }
.b.you { align-self: flex-end; background: linear-gradient(135deg, #34d399, #10b981); color: #052e22; border-bottom-right-radius: 4px; font-weight: 500; }
.b.eve { background: #e8efff; color: #0f1b3d; border-bottom-left-radius: 4px; border: 1px solid #cddbff; }
.b.fa { font-family: 'Geeza Pro', 'Avenir Next', sans-serif; font-size: 10.5pt; text-align: right; }

/* callouts and cards */
.callout { display: flex; gap: 10px; padding: 9px 13px; border-radius: 14px; margin: 10px 0; font-size: 9.4pt; break-inside: avoid; border: 1px solid; }
.callout .ci { font-size: 16pt; line-height: 1.1; }
.callout.tip { background: #fffbeb; border-color: #fde68a; }
.callout.warn { background: #fff1f2; border-color: #fecdd3; }
.callout.fun { background: #f0fdf4; border-color: #bbf7d0; }
.callout.nerd { background: #f1f5f9; border-color: #cbd5e1; }
.callout.safe { background: #eff6ff; border-color: #bfdbfe; }
.cards { display: grid; gap: 9px; margin: 8px 0; }
.cards.c2 { grid-template-columns: 1fr 1fr; }
.card { border-radius: 16px; padding: 10px 13px; background: color-mix(in srgb, var(--cc) 9%, white); border: 1px solid color-mix(in srgb, var(--cc) 35%, white); border-top: 5px solid var(--cc); break-inside: avoid; }
.ct { font-weight: 800; margin-bottom: 3px; font-size: 10.6pt; }
.cb { font-size: 9.2pt; color: #334155; }
ol.steps { counter-reset: s; list-style: none; padding: 0; margin: 8px 0; }
ol.steps li { counter-increment: s; position: relative; padding: 5px 0 5px 38px; break-inside: avoid; }
ol.steps li::before { content: counter(s); position: absolute; left: 0; top: 3px; width: 26px; height: 26px; border-radius: 50%; background: var(--c); color: #fff; font-weight: 800; display: flex; align-items: center; justify-content: center; }
.diagram { width: 100%; margin: 6px 0 10px; break-inside: avoid; }

/* faces row */
.faces { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin: 8px 0 12px; text-align: center; font-size: 8.6pt; break-inside: avoid; }
.faces > div { background: #f6f8fc; border-radius: 14px; padding: 8px 4px; }
.faces b { display: block; font-size: 9.6pt; }
.faces span { color: #64748b; }
.fc { display: flex; justify-content: center; }

/* traits */
.traits { border: 1px solid #e2e8f0; border-radius: 16px; padding: 10px 14px; margin: 8px 0; break-inside: avoid; }
.thead { font-weight: 800; margin-bottom: 6px; color: #0f1b3d; }
.trait { display: grid; grid-template-columns: 130px 1fr 30px; column-gap: 8px; align-items: center; padding: 3px 0; }
.tname { font-weight: 700; font-size: 9.4pt; }
.tval { font-weight: 800; color: #f59e0b; text-align: right; }
.tlow { grid-column: 2 / 4; font-size: 8pt; color: #64748b; margin: 1px 0 3px; }
.bar { height: 9px; background: #eef2f7; border-radius: 99px; overflow: hidden; }
.bar i { display: block; height: 100%; background: linear-gradient(90deg, #fbbf24, #f97316); border-radius: 99px; }

/* dashboard mock */
.mock { border: 1px solid #cbd5e1; border-radius: 14px; overflow: hidden; margin: 10px 0 12px; box-shadow: 0 6px 18px rgba(15,23,42,.12); break-inside: avoid; }
.mtop { background: #e2e8f0; padding: 6px 10px; display: flex; gap: 5px; align-items: center; font-size: 8pt; color: #475569; }
.mtop i { width: 9px; height: 9px; border-radius: 50%; background: #fb7185; display: inline-block; }
.mtop i:nth-child(2) { background: #fbbf24; } .mtop i:nth-child(3) { background: #34d399; }
.mtop span { margin-left: 10px; background: #fff; padding: 1px 12px; border-radius: 99px; }
.mbody { display: flex; background: #fff; }
.mside { width: 120px; background: #0f1b3d; color: #cbd5e1; padding: 10px; display: flex; flex-direction: column; gap: 5px; font-size: 8pt; }
.mside b { color: #fff; font-size: 12pt; } .mside .on { color: #7dd3fc; font-weight: 700; }
.mmain { flex: 1; padding: 10px 12px; font-size: 8pt; }
.mstat { display: flex; gap: 12px; color: #475569; margin-bottom: 6px; font-weight: 600; }
.mgrid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 14px; }
.mt .bar { margin-top: 3px; }
.mcoach { margin-top: 8px; background: #f1f5f9; padding: 5px 8px; border-radius: 8px; }
.mlog { margin-top: 6px; color: #475569; font-family: 'SF Mono', Menlo, monospace; font-size: 7pt; background: #f8fafc; padding: 5px 8px; border-radius: 8px; }

/* cheat sheet */
.cheat { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; margin: 8px 0 8px; }
.cs { border: 2px dashed #94a3b8; border-radius: 16px; padding: 8px 14px; background: #fcfdff; break-inside: avoid; }
.cs h4 { margin: 0 0 4px; color: #3b82f6; font-size: 11pt; }
.cs ul { margin: 0; padding-left: 16px; font-size: 9pt; }
.cs li { margin: 2px 0; }

/* back cover */
.back { page: back; break-before: page; height: 297mm; width: 210mm; display: flex; flex-direction: column; align-items: center; justify-content: center; color: #fff; text-align: center;
  background: radial-gradient(circle at 50% 30%, #2d4bb8 0%, #14235c 50%, #0a1030 100%); }
.back h2 { color: #fff; border: 0; font-size: 28pt; margin: 18px 0 6px; }
.back p { color: #bfd2ff; font-size: 9.6pt; max-width: 130mm; }
.back b { color: #fff; }
"""


def build_html():
    # Chapters register themselves in CHAPTERS while rendering, so build the body first.
    parts = [ch1(), ch2(), ch3(), ch4(), ch5(), ch6(), ch7(), ch8(), ch9(), ch10()]
    body = cover() + toc() + "".join(parts) + back_cover()
    sprite = f'<svg width="0" height="0" style="position:absolute"><symbol id="mini" viewBox="0 0 40 40">{mini().split(">", 1)[1].rsplit("</svg>", 1)[0]}</symbol></svg>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>EVE user guide</title><style>{CSS}</style></head>
<body>{sprite}{body}</body></html>"""


def main():
    HTML.write_text(build_html(), encoding="utf-8")
    print(f"wrote {HTML}")
    if not os.path.exists(CHROME):
        print("Chrome not found; open the HTML and print to PDF.")
        return 0
    cmd = [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF}",
        f"file://{HTML}",
    ]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    print(f"wrote {PDF}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
