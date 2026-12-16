# Coach test list

Say these to Eve (touch the pad first, then speak). Each line says what should happen.
The coach data is saved in `server/data/eves/default.coach.json`. Delete that file to start fresh.

## Batch 10: modes and memory

| Say | Expect |
| --- | --- |
| "What modes do you have?" | Eve names some modes (objection dojo, negotiation, funeral, breathing...). |
| "Start objection dojo" | Eve throws you an objection. Answer it and she scores you. |
| "Stop. Back to normal." | Normal Eve again. |
| "Boss battle" | A hard prospect role-play. |
| "Funeral for a lost deal" | A short, funny eulogy for the deal you name. |
| "Help me breathe" | A one minute breathing exercise. |
| "Remember that my manager is Sam" | Eve says she will. Touch again and ask "who is my manager?" |
| "Forget the manager thing" | The memory is gone. |
| "Use hype pack" / "zen pack" / "deadpan pack" | The personality sliders change on the dashboard. |
| "Make yourself louder" / "quieter" | The speaker volume steps up or down. "Volume 7" jumps to a level. |

Dashboard: the Coach section has a mode dropdown. Changing it changes the mode for the next touch.

## Batch 11: sales notebook

| Say | Expect |
| --- | --- |
| "Log for Acme: they want a demo next week" | Saved. "What did I note for Acme?" reads it back. |
| "Battle card for Rival Corp: slow support, high price" | Saved. "What do I say about Rival Corp?" reads it back. |
| "Acme is at proposal stage, 12 thousand" | Pipeline updated. "What deals are open?" lists it. |
| "Acme anniversary is 03-14" | Saved. Eve brings it up in the week before. |
| "I closed Acme!" | Bell sound, +100 XP. A level up plays a short fanfare. |
| "I got a no from Globex" | +10 XP and a cheer. |
| "What's my score?" | Level, XP, wins, deals, rejections. |
| "How much have you used today?" | Turns and tokens. Set `ROBOT_PRICE_IN_PER_MILLION` and `ROBOT_PRICE_OUT_PER_MILLION` in `.env` to see a cost. |

## Batch 12: first touch of the day

First touch after midnight: a short theme sound, then a good morning, the buzzword of the day, and the daily challenge. The countdown to Friday is part of every answer when it fits.

## Batch 13: Eve speaks first

Needs the Mac helper connected and the robot online.

| Do | Expect |
| --- | --- |
| Put a calendar event 8 minutes from now, wait up to 5 minutes | A soft chime, then Eve says the meeting starts soon. Once per event. |
| "Turn off meeting alerts" / "Turn them on" | The heads-ups stop or return. |
| "Power hour" | Every 10 minutes Eve nudges you to make the next call. After one hour she says it is over and goes back to normal. |
| "Turn on proactive nudges" | On weekdays 9 to 17: a note on the day of a customer anniversary, one stale-deals nudge after 10:00, and a short hype line at most every 90 minutes. |

Heads-ups wait while a conversation is running and are dropped after 10 minutes if they could not be said. If you touch the pad at the same moment, your touch wins and the heads-up comes right after.

## Webhook for a CRM

```
curl -X POST http://localhost:8787/api/coach/event \
  -H "x-eve-session: $EVE_SESSION_TOKEN" -H "content-type: application/json" \
  -d '{"type":"deal_won","account":"Acme"}'
```

Types: `win`, `deal_won`, `rejection`. The bell plays on the next touch. Without the header you get a 401.

## If something fails

- Eve does not remember: check that `server/data/eves/default.coach.json` exists and is not read only.
- Volume does not change: the robot must be connected (`robot: connected` on the dashboard).
- No bell: sounds play after the next spoken reply, not right away.
