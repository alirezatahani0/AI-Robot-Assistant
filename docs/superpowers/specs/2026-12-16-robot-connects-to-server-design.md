# Robot connects to the server

## Goal

The robot opens the connection to the Eve server and introduces itself. The server stops looking for the robot by IP address. Plugging the robot in is enough: it finds the server, says hello, and a touch starts a voice turn.

## Why

Today the server pulls from the robot. The ESP32 runs its own small servers (HTTP for touch and face, port 8080 for playback, port 8081 for the mic) and the Mac connects to them using `ROBOT_ESP_HOST`. The router hands out new addresses (`.103`, then `.100`, then `.103` again), and when the address changes the server polls a stranger and never sees a touch. The robot should call the server instead, so no address has to be kept in step.

## Current state

- Server: `esp.ts` polls `GET /ptt` every 200 ms, sets the face with `GET /face`, and pushes reply audio to port 8080. `esp-mic.ts` pulls mic audio from port 8081. `voice.ts` drives the turn. `config.ts` holds `espHost`, `espPlayPort`, `espMicPort`.
- Robot (`firmware/bringup/src/main.cpp`): `WebServer` on 80, `WiFiServer` on 8080 and 8081, a touch flag that `/ptt` returns once, OTA, and the face player.
- The Mac helper already connects out to the server over WSS, so it needs no change.

## Behavior

1. The robot joins Wi‑Fi, then looks for the server.
2. It opens one WebSocket to the server and sends a hello with its name, firmware version, IP, and token.
3. The server accepts it and shows the robot as connected.
4. On touch, the robot sends a touch message. The server starts a turn exactly as it does today.
5. During the turn the server tells the robot which face to show, turns the mic stream on and off, and sends the reply audio.
6. If the connection drops, the robot reconnects by itself. If the server restarts, the robot reconnects within about 10 seconds.

## How the robot finds the server

- **On the home network:** the robot broadcasts a short UDP message (`EVE?`) to port 8791 every 2 seconds while it has no server. The server answers the sender with `EVE! <port>`. The robot takes the sender's address from that reply. Nothing is configured.
- **Fixed server (later, for a cloud server):** `secrets.h` may define `EVE_SERVER_HOST` and `EVE_SERVER_PORT`. When set, discovery is skipped.
- After a drop, the robot retries the last known server for 5 seconds, then goes back to broadcasting.

## Connection and messages

One WebSocket, `ws://<server>:8787/robot`, on the existing server port. The robot sends its hello within 2 seconds or the server closes the socket, the same way the Mac helper is handled.

Text frames carry JSON. Binary frames carry audio and begin with one type byte.

Robot to server:

| Frame | Meaning |
| --- | --- |
| text `{"t":"hello","id":"robot-bringup","fw":"<version>","ip":"<ip>","token":"<token>"}` | First message. The server compares the token in constant time |
| text `{"t":"touch"}` | A touch finished and should start a turn |
| text `{"t":"play_done"}` | The robot finished playing the reply |
| binary `0x01` + int16 LE PCM at 16 kHz | Mic audio, sent only while the mic is on |

Server to robot:

| Frame | Meaning |
| --- | --- |
| text `{"t":"hello_ok"}` | Hello accepted. A wrong token gets a close instead |
| text `{"t":"face","state":"listen"}` | Same states as today: `listen`, `think`, `speak`, `idle` |
| text `{"t":"mic","on":true}` and `{"t":"mic","on":false}` | Start and stop the mic stream |
| text `{"t":"play_begin","bytes":N}` | Reply audio of N bytes follows |
| binary `0x02` + int16 LE PCM at 16 kHz | A piece of reply audio, at most 4096 bytes after the type byte |
| text `{"t":"play_end"}` | No more reply audio |

Rules:

- One robot is active at a time. A new connection with a valid token replaces the old one.
- The server paces reply audio by waiting until the socket has under 64 KB buffered before it sends the next piece. The robot writes each piece to the speaker as it arrives, so the speaker sets the pace.
- A ping every 5 seconds keeps the connection honest. Two missed pongs close it.

## Server changes

New files:

- `server/src/robot-hub.ts` — `RobotHub`. Owns the `/robot` WebSocket, the token check, and the single active robot. It exposes the same three things `voice.ts` uses today: wait for a touch, set the face, play reply audio. It also exposes the mic as a start and stop with a callback, and a `status()` with connected, id, ip, and last seen.
- `server/src/robot-discovery.ts` — the UDP responder on port 8791.

Changed files:

- `voice.ts` uses `RobotHub` in place of `EspClient` and `EspMic`. The turn logic does not change.
- `esp.ts` and `esp-mic.ts` are removed. The reply gain (`applyGain`, `ROBOT_ESP_GAIN`) moves into `RobotHub` so the volume setting keeps working.
- `config.ts` drops `espHost`, `espPlayPort`, `espMicPort`, and the `resolveEspHost` address override. It adds `robotToken` (`ROBOT_TOKEN`) and `robotDiscoveryPort`.
- `app.module.ts` and `nest-app.ts` register the hub and attach it to the main HTTP server at `/robot`.
- The status endpoint and the dashboard report whether the robot is connected and its IP. The robot's IP is shown there because wireless updates still need it.
- `.env.example` files drop `ROBOT_ESP_HOST` and add `ROBOT_TOKEN`.

## Robot changes

New files:

- `firmware/bringup/src/eve_link.cpp` and `include/eve_link.h` — discovery, the WebSocket client, reconnects, and message handling. `main.cpp` supplies small callbacks: show a face, start or stop the mic stream, write a block to the speaker.
- A small pure header for message building and parsing, so it can be tested on the computer, in the same way `test_face_flow.cpp` is.

Changed files:

- `main.cpp` removes the 8080 and 8081 servers, `/ptt`, and the polling functions. The touch code sends a touch message instead of setting a flag. The mic read loop moves into the main loop and runs only while the server has the mic on. Playback uses the existing speaker code and still stops and restarts the mic around it.
- `platformio.ini` adds the `links2004/WebSockets` library.
- `secrets.example.h` adds `ROBOT_TOKEN` and the optional `EVE_SERVER_HOST` and `EVE_SERVER_PORT`.
- Kept: OTA, the face player, and the small HTTP page with `/face`, `/price`, and `/facestat` for checking things by hand.

Touch while not connected: a short low beep and no turn, so a silent robot is not mistaken for a working one.

## Failure behavior

- The server goes away mid-turn: the robot stops the mic, drops to the idle face, and reconnects.
- The robot goes away mid-turn: the server closes the Realtime session and goes back to waiting for a touch.
- Wrong token: the server closes the socket and logs one line without the token. The robot shows the failure on the serial console and keeps retrying slowly.
- Two robots: the newer valid one wins, and the server logs the replacement.

## Testing

- Server: a fake robot client that connects, sends hello, touches, streams mic frames, and receives a face change and reply audio. Cases for a wrong token, no hello in time, a second robot replacing the first, and paced audio. A discovery test that sends `EVE?` and checks the reply.
- Existing server and executor tests keep passing.
- Firmware: host tests for message building and parsing. The device build must compile.
- Live check: flash over the air, restart the server with no `ROBOT_ESP_HOST` anywhere, and confirm the dashboard shows the robot connected within about 10 seconds. Run a full voice turn. Restart the server and confirm the robot returns without a reset. Change the robot's address by restarting the router lease or the robot, and confirm nothing needs editing.

## Rollout and risk

The first flash goes over the air to the robot's current address. After that the new link carries everything. If the new firmware fails to connect, the old pull path is gone, so recovery is a USB cable and `pio run -t upload`. The old firmware stays in git.

## Out of scope

- Encrypting the robot link (`wss`). It stays on the home network for now and is the first step when the server moves to the cloud.
- More than one robot.
- Starting the server at login. The server still has to be running, and that is a separate roadmap item.
- Any change to OpenAI, personality, or the Mac helper.
