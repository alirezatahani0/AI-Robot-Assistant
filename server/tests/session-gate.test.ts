import { EventEmitter } from "node:events";
import { describe, expect, it } from "vitest";

import { flushAudioOnSessionUpdated, RealtimeMicPipe } from "../src/session-gate.js";

describe("RealtimeMicPipe", () => {
  it("holds mic audio, including preroll, until session.updated, then flushes in order", () => {
    const sent: string[] = [];
    const pipe = new RealtimeMicPipe((chunk) => sent.push(chunk.toString("utf8")));

    pipe.push(Buffer.from("early"));
    pipe.push(Buffer.from("preroll"));
    pipe.onSocketOpen();
    pipe.push(Buffer.from("after-open"));
    expect(sent).toEqual([]);

    pipe.onSessionUpdated();
    expect(sent).toEqual(["early", "preroll", "after-open"]);
  });

  it("sends later mic chunks immediately after session.updated", () => {
    const sent: string[] = [];
    const pipe = new RealtimeMicPipe((chunk) => sent.push(chunk.toString("utf8")));

    pipe.push(Buffer.from("held"));
    pipe.onSocketOpen();
    expect(sent).toEqual([]);

    pipe.onSessionUpdated();
    expect(sent).toEqual(["held"]);

    pipe.push(Buffer.from("live"));
    expect(sent).toEqual(["held", "live"]);
  });

  it("flushes held audio only when session.updated arrives", () => {
    const sent: string[] = [];
    const pipe = new RealtimeMicPipe((chunk) => sent.push(chunk.toString("utf8")));
    const rt = new EventEmitter();

    pipe.push(Buffer.from("held"));
    pipe.onSocketOpen();
    flushAudioOnSessionUpdated(rt, pipe);

    rt.emit("event", { type: "session.created" });
    expect(sent).toEqual([]);

    rt.emit("event", { type: "session.updated" });
    expect(sent).toEqual(["held"]);
  });
});
