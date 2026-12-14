import { describe, expect, it } from "vitest";

import { resolveEspHost } from "../src/config.js";

describe("resolveEspHost", () => {
  it("uses the live robot when the saved host is the old Mac address", () => {
    expect(resolveEspHost({ ROBOT_ESP_HOST: "192.168.0.102" })).toBe("192.168.0.103");
  });

  it("uses the live robot when no host is configured", () => {
    expect(resolveEspHost({})).toBe("192.168.0.103");
  });

  it("uses the live robot when the saved host is the old robot address", () => {
    expect(resolveEspHost({ ROBOT_ESP_HOST: "192.168.0.101" })).toBe("192.168.0.103");
  });

  it("keeps an explicit robot host", () => {
    expect(resolveEspHost({ ROBOT_ESP_HOST: "192.168.0.103" })).toBe("192.168.0.103");
    expect(resolveEspHost({ EVE_ESP_HOST: "192.168.0.110", ROBOT_ESP_HOST: "192.168.0.102" })).toBe(
      "192.168.0.110",
    );
  });
});
