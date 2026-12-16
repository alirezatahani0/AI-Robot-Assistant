import { timingSafeEqual } from "node:crypto";

import { config } from "./config.js";

/** True when the x-eve-session header matches the configured session token. */
export function sessionOk(given: string | undefined): boolean {
  const expected = (process.env.EVE_SESSION_TOKEN || config.sessionToken).trim();
  if (!given || !expected) return false;
  const left = Buffer.from(given);
  const right = Buffer.from(expected);
  if (left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}
