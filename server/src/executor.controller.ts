import { timingSafeEqual } from "node:crypto";
import { Body, Controller, Headers, HttpStatus, Inject, Post, Res } from "@nestjs/common";
import type { Response } from "express";

import { config } from "./config.js";
import { validateExecutorCommand } from "./executor.command.js";
import { ExecutorHub } from "./executor.hub.js";

function sessionOk(given: string | undefined): boolean {
  const expected = (process.env.EVE_SESSION_TOKEN || config.sessionToken).trim();
  if (!given || !expected) return false;
  const left = Buffer.from(given);
  const right = Buffer.from(expected);
  if (left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}

function logCommand(accepted: boolean, command: string, status: string): void {
  const stamp = new Date().toISOString();
  console.log(`${stamp} executor ${accepted ? "accepted" : "rejected"} ${command} ${status}`);
}

@Controller("api/executor")
export class ExecutorController {
  constructor(@Inject(ExecutorHub) private readonly hub: ExecutorHub) {}

  @Post("command")
  async command(
    @Body() body: { command?: unknown },
    @Headers("x-eve-session") session: string | undefined,
    @Res() res: Response,
  ) {
    if (!sessionOk(session)) {
      logCommand(false, "", "missing session");
      res.status(HttpStatus.UNAUTHORIZED).json({ ok: false, status: "Eve session required" });
      return;
    }
    const command = validateExecutorCommand(body?.command);
    if (!command) {
      logCommand(false, typeof body?.command === "string" ? body.command : "", "command rejected");
      res.status(HttpStatus.BAD_REQUEST).json({ ok: false, status: "command rejected" });
      return;
    }
    if (!this.hub.connected()) {
      logCommand(false, command, "executor not connected");
      res.status(HttpStatus.SERVICE_UNAVAILABLE).json({
        ok: false,
        status: "Mac executor is not connected",
      });
      return;
    }
    const result = await this.hub.run(command);
    logCommand(result.ok, command, result.status);
    res.status(result.ok ? HttpStatus.OK : HttpStatus.BAD_GATEWAY).json(result);
  }
}
