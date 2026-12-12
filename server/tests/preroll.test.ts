import { describe, expect, it } from "vitest";

import { PcmPreroll } from "../src/preroll.js";

describe("PcmPreroll", () => {
  it("holds early mic chunks until the Realtime socket is ready, then sends them in order", () => {
    const sent: string[] = [];
    const preroll = new PcmPreroll((chunk) => sent.push(chunk.toString("utf8")));

    preroll.push(Buffer.from("one"));
    preroll.push(Buffer.from("two"));
    expect(sent).toEqual([]);

    preroll.open();
    expect(sent).toEqual(["one", "two"]);

    preroll.push(Buffer.from("three"));
    expect(sent).toEqual(["one", "two", "three"]);
  });
});
