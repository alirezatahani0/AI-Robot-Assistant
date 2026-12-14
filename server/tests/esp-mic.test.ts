import { createServer } from "node:net";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { EspMic } from "../src/esp-mic.js";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

describe("ESP mic voice path", () => {
  it("listens with the ESP mic and does not start the Mac mic", () => {
    const voice = readFileSync(join(ROOT, "src/voice.ts"), "utf8");
    const realtime = readFileSync(join(ROOT, "src/realtime.ts"), "utf8");
    expect(voice).toContain("EspMic");
    expect(voice).not.toContain("new MacMic");
    expect(realtime).not.toContain("MacMic");
  });

  it("streams robot PCM and resamples it to 24 kHz", async () => {
    const server = createServer((socket) => {
      const header = Buffer.alloc(8);
      header.write("MIC1", 0, "ascii");
      header.writeUInt32LE(16_000, 4);
      const pcm = Buffer.alloc(1600 * 2);
      for (let i = 0; i < 1600; i += 1) pcm.writeInt16LE(i % 200, i * 2);
      socket.write(Buffer.concat([header, pcm]));
    });
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
    const address = server.address();
    const port = typeof address === "object" && address ? address.port : 0;

    const chunks: Buffer[] = [];
    const mic = new EspMic("127.0.0.1", port);
    mic.start((chunk) => chunks.push(chunk));
    await new Promise((resolve) => setTimeout(resolve, 200));
    mic.stop();
    await new Promise<void>((resolve) => server.close(() => resolve()));

    const bytes = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
    const samples = bytes / 2;
    expect(samples).toBeGreaterThan(2000);
    expect(samples).toBeLessThan(2800);
  });

  it("tells the user to speak toward the robot mic", () => {
    const guide = readFileSync(join(ROOT, "..", "docs/user-guide.md"), "utf8");
    expect(guide).toMatch(/robot mic/i);
    expect(guide).toMatch(/Speak toward the robot/);
    expect(guide).not.toMatch(/listens with the Mac mic/);
    expect(guide).not.toMatch(/Speak toward the Mac microphone/);
  });

  it("streams ESP mic audio after BOOT", () => {
    const firmware = readFileSync(
      join(ROOT, "..", "firmware/bringup/src/main.cpp"),
      "utf8",
    );
    expect(firmware).toContain("g_mic_server");
    expect(firmware).toContain("MIC1");
    expect(firmware).toContain("mic_server_poll");
    expect(firmware).toContain("g_http.handleClient()");
  });

  it("starts a listen turn from the TTP223 on GPIO 4", () => {
    const firmware = readFileSync(
      join(ROOT, "..", "firmware/bringup/src/main.cpp"),
      "utf8",
    );
    const voice = readFileSync(join(ROOT, "src/voice.ts"), "utf8");
    const guide = readFileSync(join(ROOT, "..", "docs/user-guide.md"), "utf8");
    expect(firmware).toContain("PIN_TOUCH = 4");
    expect(firmware).toContain("INPUT_PULLDOWN");
    expect(firmware).toContain("digitalRead(PIN_TOUCH) == HIGH");
    expect(firmware).not.toContain("digitalRead(0)");
    expect(voice).toContain("waiting for touch");
    expect(voice).not.toContain("waiting for BOOT");
    expect(guide).toMatch(/Touch the pad/);
    expect(guide).not.toMatch(/Press \*\*BOOT\*\*/);
  });

  it("keeps only the minimal mic driver and stream", () => {
    const firmware = readFileSync(
      join(ROOT, "..", "firmware/bringup/src/main.cpp"),
      "utf8",
    );
    expect(firmware).not.toContain("/micclk");
    expect(firmware).not.toContain("/micframe");
    expect(firmware).not.toContain("/micbin");
    expect(firmware).not.toContain("/micraw");
    expect(firmware).not.toContain("soc/i2s_struct.h");
    expect(firmware).toContain("PIN_MIC_BCLK = 26");
    expect(firmware).toContain("PIN_MIC_WS = 25");
    expect(firmware).toContain("PIN_MIC_SD = 35");
    expect(firmware).toContain("I2S_CHANNEL_FMT_RIGHT_LEFT");
    expect(firmware).toContain("I2S_COMM_FORMAT_STAND_I2S");
    expect(firmware).toContain("I2S_BITS_PER_CHAN_32BIT");
    expect(firmware).toContain("i2s_driver_install(I2S_NUM_0");
    expect(firmware).toContain("g_mic_server");
    expect(firmware).toContain("MIC1");
  });
});
