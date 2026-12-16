# Robot connects to the server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The robot opens the connection to the Eve server and introduces itself, so the server no longer needs the robot's IP address.

**Architecture:** A new `RobotHub` on the server owns one WebSocket at `/robot` (auth, touch, face, mic on/off, reply audio) plus a UDP responder so the robot can find the server. The robot gets a small link module (`eve_link`) with a pure message header that can be tested on the computer. `voice.ts` swaps `EspClient` and `EspMic` for the hub. The turn logic does not change.

**Tech Stack:** NestJS, `ws`, Node `dgram`, vitest; ESP32 Arduino with `links2004/WebSockets`, PlatformIO, a host C++ test.

**Spec:** `docs/superpowers/specs/2026-12-16-robot-connects-to-server-design.md`

## Global Constraints

- WebSocket path `/robot` on the existing server port. Discovery on UDP port `8791`: robot sends `EVE?`, server replies `EVE! <port>`.
- Robot text frames: `hello` (`id`, `fw`, `ip`, `token`), `touch`, `play_done`. Robot binary frame: `0x01` + int16 LE PCM at 16 kHz.
- Server text frames: `hello_ok`, `face` (`state`: `listen`, `think`, `speak`, `idle`), `mic` (`on`), `play_begin` (`bytes`), `play_end`. Server binary frame: `0x02` + int16 LE PCM at 16 kHz, at most 4096 bytes after the type byte.
- Hello must arrive within 2 seconds. Token compared in constant time. One active robot; a newer valid one replaces the old one.
- Reply audio is paced: send the next piece only when the socket has under 64 KB buffered.
- Ping every 5 seconds; two missed pongs close the connection.
- Tokens never appear in logs or output.
- Kept on the robot: OTA, the face player, and the HTTP page with `/face`, `/price`, `/facestat`. Removed: ports 8080 and 8081 and `/ptt`.

## Review Focus

- Touch arrives while no turn is waiting: it must not leave the robot stuck on the listen face (server answers with the idle face).
- Robot disconnects during a turn (mic on, or mid-reply): the server must not hang forever waiting for `play_done` or touch.
- Garbage frames (bad JSON, unknown type, binary before hello, oversized frame): ignored or closed, never a crash.
- Server restarts while the robot is up: robot reconnects without a reset.
- Reply audio of odd length or zero length: no crash and no hang.

## File Structure

- Create `server/src/robot-hub.ts` — WebSocket hub, protocol, status, audio pacing.
- Create `server/src/robot-discovery.ts` — UDP responder.
- Modify `server/src/voice.ts`, `voice.service.ts`, `config.ts`, `app.module.ts`, `nest-app.ts`, `main.ts`, `eves/eves.controller.ts`, `public/index.html`.
- Delete `server/src/esp.ts`, `server/src/esp-mic.ts`, `server/tests/esp-host.test.ts`, `server/tests/esp-mic.test.ts`.
- Create `server/tests/robot-hub.test.ts`, `server/tests/robot-discovery.test.ts`.
- Create `firmware/bringup/include/eve_proto.h`, `include/eve_link.h`, `src/eve_link.cpp`, `test_eve_proto.cpp`.
- Modify `firmware/bringup/src/main.cpp`, `platformio.ini`, `include/secrets.example.h`, local `include/secrets.h`.
- Docs: `README.md`, `docs/user-guide.md`, `docs/roadmap.html`, `.env.example`, `server/.env.example`.

---

### Task 1: RobotHub (server protocol)

**Files:** Create `server/src/robot-hub.ts`; Test `server/tests/robot-hub.test.ts`

**Interfaces:**
- Produces: `class RobotHub` with `constructor(options?: { token?: string; gain?: number; helloTimeoutMs?: number; pingMs?: number })`, `attach(server: http.Server): void`, `close(): void`, `connected(): boolean`, `status(): { connected: boolean; id: string | null; ip: string | null; lastSeen: number | null }`, `waitForTouch(): Promise<void>`, `setFace(state: string): Promise<void>`, `mic: { start(onPcm: (pcm24: Buffer) => void): void; stop(): void }`, `playPcm24(pcm24: Buffer): Promise<void>`.
- Mic frames are resampled from 16 kHz to 24 kHz with `resamplePcm16`. Reply audio is resampled 24 kHz to 16 kHz and scaled with `applyGain` before sending.

- [ ] **Step 1: Write failing tests** with a real `ws` client against a hub on an `http` server: good hello gets `hello_ok` and `status().connected`; wrong token closes; no hello within the timeout closes; binary before hello is ignored/closed; touch resolves `waitForTouch`; touch with no waiter returns an idle face frame; `setFace` sends a face frame and is a no-op when disconnected; `mic.start` sends `{"t":"mic","on":true}`, robot binary frames reach the callback as 24 kHz PCM, `mic.stop` sends off; `playPcm24` sends `play_begin`, paced binary frames of at most 4096 bytes, `play_end`, and resolves on `play_done`; `playPcm24` rejects when disconnected and when the robot drops before `play_done`; a second valid robot replaces the first; bad JSON and unknown types do not crash; zero-length audio resolves.
- [ ] **Step 2: Run** `cd server && npx vitest run tests/robot-hub.test.ts` — expect FAIL (module missing).
- [ ] **Step 3: Implement** `robot-hub.ts` with `ws` `WebSocketServer({ server, path: "/robot" })`, a hello timer, `timingSafeEqual` token check, ping timer, and the rules in Global Constraints.
- [ ] **Step 4: Run** the same command — expect PASS.

### Task 2: Discovery responder

**Files:** Create `server/src/robot-discovery.ts`; Test `server/tests/robot-discovery.test.ts`

**Interfaces:**
- Produces: `class RobotDiscovery` with `start(port: number, wsPort: number): Promise<number>` (returns the bound UDP port) and `close(): Promise<void>`.

- [ ] **Step 1: Write failing tests**: sending `EVE?` returns `EVE! <wsPort>` to the sender; any other payload gets no reply; `close` frees the port.
- [ ] **Step 2: Run** `npx vitest run tests/robot-discovery.test.ts` — expect FAIL.
- [ ] **Step 3: Implement** with `dgram.createSocket({ type: "udp4", reuseAddr: true })` bound to `0.0.0.0`.
- [ ] **Step 4: Run** — expect PASS.

### Task 3: Wire the server and remove the pull path

**Files:** Modify the files listed above; delete the four old files; update `server/tests/http.test.ts` and add status coverage.

- [ ] **Step 1: Write failing tests**: `/api/status` includes `robot: { connected: false, ... }` and flips to connected after a fake robot says hello (extend `http.test.ts`); `voice.ts` source uses the hub and not `EspClient`, `EspMic`, or `MacMic` (replaces the old `esp-mic.test.ts` source check).
- [ ] **Step 2: Run** `npx vitest run` — expect the new tests FAIL.
- [ ] **Step 3: Implement**: config adds `robotToken` and `robotDiscoveryPort` and drops the three ESP address fields and `resolveEspHost`; `app.module.ts` registers `RobotHub`; `nest-app.ts` attaches it to the main HTTP server and starts discovery (port 0 in tests), and closes both; `voice.ts` takes the hub and replaces `esp`/`mic`; `voice.service.ts` injects it; `eves.controller.ts` adds `robot` to `/api/status`; `public/index.html` shows the robot state; `main.ts` logs the robot link instead of the ESP host; `.env.example` files drop `ROBOT_ESP_HOST` and add `ROBOT_TOKEN`.
- [ ] **Step 4: Run** `npx vitest run` and `npx tsc --noEmit -p tsconfig.json` — expect all PASS and no type errors.

### Task 4: Robot firmware

**Files:** Create `eve_proto.h`, `eve_link.h`, `eve_link.cpp`, `test_eve_proto.cpp`; modify `main.cpp`, `platformio.ini`, `secrets.example.h`, local `secrets.h`.

**Interfaces:**
- `eve_proto.h` (pure, no Arduino): `eve_build_hello(char* out, size_t cap, const char* id, const char* fw, const char* ip, const char* token) -> int`; `eve_parse_text(const char* json, EveMsg* out) -> bool` where `EveMsg` has `type` (`EVE_HELLO_OK`, `EVE_FACE`, `EVE_MIC`, `EVE_PLAY_BEGIN`, `EVE_PLAY_END`, `EVE_UNKNOWN`), `state[12]`, `on`, `bytes`; `eve_parse_discovery_reply(const char* text, uint16_t* port) -> bool`.
- `eve_link.h`: `EveLinkHooks { face, mic, play_begin, play_data, play_end }`, `eve_link_begin`, `eve_link_tick`, `eve_link_connected`, `eve_link_send_touch`, `eve_link_send_mic`, `eve_link_send_play_done`.

- [ ] **Step 1: Write failing host test** `g++ -std=c++17 -I firmware/bringup/include firmware/bringup/test_eve_proto.cpp -o /tmp/test_eve_proto && /tmp/test_eve_proto`: hello JSON contains id, fw, ip, token and fits the buffer; parser handles each server message, ignores unknown types and malformed text, rejects an over-long `state`; discovery reply parses `EVE! 8787` and rejects other text.
- [ ] **Step 2: Run** — expect compile FAIL (header missing).
- [ ] **Step 3: Implement** `eve_proto.h`, then run — expect PASS.
- [ ] **Step 4: Implement** `eve_link.cpp` (UDP broadcast discovery every 2 s, optional fixed server from `secrets.h`, `WebSocketsClient` with 2 s reconnect and 5 s heartbeat, retry last server for 5 s before rediscovering) and update `main.cpp`: remove ports 8080 and 8081, `/ptt`, `play_server_poll`, `mic_server_poll`, `read_exact`; touch sends `touch` when connected and plays a low beep when not; mic streaming in `loop()` only while the server has the mic on (25 s safety stop); playback hooks write to the speaker as frames arrive and stop and restart the mic around it.
- [ ] **Step 5: Build** `cd firmware/bringup && pio run -e esp32dev` — expect SUCCESS.

### Task 5: Docs, live check, commit, push

- [ ] **Step 1:** Update `README.md`, `docs/user-guide.md`, and `docs/roadmap.html` (F23 done, new "robot connects out" row done).
- [ ] **Step 2: Full suites**: `cd server && npx vitest run`; `cd executor && python3.14 -m unittest test_commands test_security`; host firmware test; `pio run`.
- [ ] **Step 3: Live check** after flashing over the air: restart the server, confirm the dashboard shows the robot connected, run a voice turn, restart the server and confirm the robot returns.
- [ ] **Step 4: Commit and push** in two commits: calendar delete plus roadmap, then the robot link.
