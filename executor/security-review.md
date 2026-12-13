# Mac executor bridge security review

**Scope:** uncommitted Mac executor work in `executor/` and the server channel in `server/src/executor.hub.ts`, `server/src/executor.controller.ts`, `server/src/nest-app.ts`, `server/src/app.module.ts`, `server/src/main.ts`, and `server/src/config.ts`.

**Verdict:** Not ready. The helper is a privileged Mac bridge with no authentication, no session gate, and no parameter sanitization. It does not currently expose a free-form shell, but any client that can reach the Nest server can drive the connected Mac helper.

The security tests in `executor/test_security.py` and `server/tests/executor-security.test.ts` describe the intended contract. The application code does not implement that contract.

## What is in good shape

- The Mac helper accepts only four verbs: `OPEN_CALENDAR`, `OPEN_NOTES`, `OPEN_APP`, `SET_REMINDER`. Unknown verbs such as `SHELL id` or `LOCK_SCREEN` are rejected in `parse_command`.
- Calendar and Notes use fixed AppleScript strings.
- `subprocess.run` is called with an argv list. There is no `shell=True`.
- Reminder text is escaped for `\` and `"` before it is placed in the AppleScript string (`_as_string` in `executor/commands.py`).
- Default executor config points at `ws://127.0.0.1:8787/executor`.
- `createNestEveApp` binds `127.0.0.1` when `host` is omitted. Tests use that default.

Those controls stop classic shell interpolation. They do not stop unauthenticated callers from using the helper.

## Findings

### Critical — HTTP command API has no authentication

`POST /api/executor/command` in `server/src/executor.controller.ts` trims `body.command` and forwards it. There is no session header check, no CSRF token, and no origin check.

`server/src/main.ts` listens on `config.host`, and `server/src/config.ts` defaults that bind to `0.0.0.0`. With the Mac helper connected, any LAN client can ask the helper to open Calendar, Notes, an arbitrary app, or create a reminder.

Nest’s Express adapter also parses `application/x-www-form-urlencoded` bodies. A browser form POST can therefore populate `command` if the browser can reach the server. There is no CSRF defense on this state-changing route.

The new tests expect missing or wrong `x-eve-session` to return 401. The controller never reads that header, and `EVE_SESSION_TOKEN` is unused.

**Impact:** remote, unauthenticated use of a privileged local helper.

### Critical — WebSocket `/executor` accepts any client and treats it as the Mac helper

`ExecutorHub.attach` in `server/src/executor.hub.ts` opens `WebSocketServer` on `/executor` with no `verifyClient`, no Origin check, and no token handshake.

On connection it immediately does `this.socket?.close()` and stores the new socket. `connected()` becomes true as soon as the socket is `OPEN`. HTTP commands are then sent to whichever client connected last.

A network client can:

- displace the real Mac helper
- receive forwarded command text
- reply with arbitrary `ok` / `status` values, which the hub returns to the HTTP caller

`eve_executor.py` and `ws_client.py` never send a token. `executor/config.json` has no token field. The server never reads `EVE_EXECUTOR_TOKEN`.

The security tests expect a missing or wrong token to drop the socket. The hub currently keeps that socket and makes it the active executor.

**Impact:** channel takeover, helper denial of service, spoofed command results.

### High — server forwards raw command strings

The HTTP handler only checks that the trimmed command is non-empty. It does not apply the four-verb allowlist, length caps, or character checks. Injection-like strings, oversized parameters, and unknown verbs are forwarded whenever a socket is connected.

The Mac helper is the only gate. A compromised, spoofed, or future helper would receive the raw string. Defense in depth is missing on the server.

The security test `rejects injection, oversized, and unknown commands before forwarding` expects HTTP 400 and zero forwarded messages. The current controller does the opposite.

### High — executor parameters are not sanitized

`parse_command` is a verb allowlist, not a parameter allowlist.

`OPEN_APP` accepts any non-empty remainder, including:

- shell metacharacters
- paths such as `/Applications/Terminal.app` or `../Terminal`
- embedded newlines
- names longer than the 64-character cap the tests expect

`SET_REMINDER` accepts any non-empty remainder, including metacharacters and strings longer than the oversized-input tests expect.

Those payloads are not executed as shell commands, because `open` and `osascript` are invoked with argv. They are still accepted, contrary to the requested sanitization rules and `test_security.py`.

### High — `OPEN_APP` can launch any installed application

There is no app-name allowlist. An unauthenticated caller can launch Terminal, Script Editor, or any other installed app. That is privileged local action. It is not the same as passing an attacker command line to a shell, but it is enough to start high-privilege GUI apps on the Mac.

Path-like names are also accepted. `open -a` may treat some of those as application paths.

### Medium — no shared secret anywhere in config

Token handling is absent, not merely weak:

- no server env/config field for executor or session tokens
- no executor config token
- no handshake, timeout, or fail-closed check when a token is missing
- no constant-time compare, because there is nothing to compare
- `.env.example` and `server/.env.example` do not document executor auth

If tokens are added later, the hub currently marks a socket connected before any auth message. An unauthenticated connect would still kick the real helper unless the new socket is held pending auth.

### Medium — transport and client trust

- The client only allows `ws://`. TLS cannot be configured.
- The handshake accepts any response whose status line contains `101`. It does not verify `Sec-WebSocket-Accept`.
- `_recv_text` trusts the advertised frame length, including 64-bit lengths, with no cap. A malicious or MITM server can exhaust helper memory.
- If `config.json` is pointed at another host, that host can send commands to the helper. The helper will run any command that `parse_command` accepts.

Default config is localhost, which reduces this risk on a stock install. The code does not enforce localhost.

### Low — missing audit log and weak result handling

Accepted and rejected commands are not logged with timestamps.

Hub `onMessage` returns executor `status` strings with no length cap. A rogue WebSocket client can stuff a large status into the HTTP response.

`(body?.command || "").trim()` assumes `command` is a string. A non-string value throws instead of returning a clean 400.

`commands.md` has no security section describing allowlist or token requirements.

## Allowlist audit

| Check | Server | Mac helper |
| --- | --- | --- |
| Exact four verbs | No | Yes |
| Reject unknown verbs | No | Yes |
| Reject extra words on no-arg verbs | No | Yes (`OPEN_CALENDAR now` fails exact match) |
| App-name allowlist | No | No |
| Reject metacharacters | No | No |
| Reject paths / `..` | No | No |
| Length caps | No | No |
| Reject before forward | No | N/A |

The helper allowlist is verb-level only. That is not the sanitizing allowlist the security tests and hardening request require.

## Token audit

There is no token handling to audit beyond “missing.”

- HTTP clients are not authenticated.
- WebSocket clients are not authenticated.
- The helper does not present a token.
- Tests set `EVE_EXECUTOR_TOKEN` and `EVE_SESSION_TOKEN`; production code never reads them.
- Missing token config cannot fail closed, because auth is not implemented.

## Input sanitization audit

Server: trim, then forward.

Helper:

- `strip()` on the whole line and on parameters
- reject empty `OPEN_APP` / `SET_REMINDER` parameters
- AppleScript quote/backslash escaping for reminder text

No charset filter, no path filter, no length cap, no newline rejection.

Reminder quoting is sufficient against a classic AppleScript string breakout using a quote or backslash. That is not a substitute for rejecting unexpected characters before execution.

## Arbitrary command execution

No current path runs an attacker-controlled shell command.

Reasons:

- unknown verbs are rejected by the helper
- `open` and `osascript` are started with argv lists
- Calendar/Notes scripts are constants
- reminder text is quoted into one AppleScript string

What an unauthenticated caller can still do if the helper is connected:

- open Calendar or Notes
- launch any app name/path `open -a` will accept
- create a reminder with attacker-chosen text

That is privileged Mac control without authentication. It is the main production risk. It becomes closer to arbitrary execution if `OPEN_APP` is allowed to launch Terminal or a user-controlled `.app`.

A spoofed WebSocket server can also send any of those four commands to the helper. The helper does not authenticate the server.

## Bug notes

Clear bugs relative to the current security tests and the requested hardening:

1. **Unauthenticated HTTP command forward.** `ExecutorController.command` never checks a session token and does not return 401.
2. **Unauthenticated executor socket.** `ExecutorHub` accepts the first message from any `/executor` client and immediately replaces the active helper. No token is required.
3. **Server does not reject unsafe commands.** Injection-like, oversized, and unknown commands are forwarded instead of returning 400.
4. **Helper parser accepts payloads the security tests require it to reject.** `parse_command` returns success for metacharacter, path, newline, and oversized parameters.
5. **Auth env vars are unused.** Tests set `EVE_EXECUTOR_TOKEN` and `EVE_SESSION_TOKEN`; `config.ts`, the hub, the controller, and the Python client ignore them.
6. **New socket is trusted before auth.** Even after a token handshake is added, the current `connection` handler would still drop the real helper unless the socket stays untrusted until auth succeeds.

These are recorded as notes only. No application code was changed by the review.

## Recommendations

1. Require a session token on `POST /api/executor/command` and fail closed if the token is unset.
2. Require a shared executor token before a WebSocket is stored as the active helper. Do not close the current helper until the new socket authenticates.
3. Enforce the same allowlist, length caps, and character rules on the server before forward, and again in the helper.
4. Restrict `OPEN_APP` to a display-name allowlist. Reject paths, `..`, flags, and metacharacters.
5. Bind the privileged channel to localhost unless there is an explicit, authenticated remote mode.
6. Add CSRF protection or require a non-simple content type plus session header, and do not accept form-encoded command posts.
7. Cap WebSocket frame size, verify the handshake, log accept/reject decisions, and document the token requirement in `commands.md`.

Until those controls exist, treat the bridge as an unauthenticated remote Mac action service.

## Fix notes

The WebSocket channel now uses WSS on a local TLS port with a self-signed certificate. The shared token is still required after the encrypted connection opens. A missing token, a wrong token, a plain `ws://` client, or a command sent before auth is dropped. App names and reminder text are checked before the server forwards them and again before the helper runs them. URL commands stay rejected. Encryption does not replace authentication.
