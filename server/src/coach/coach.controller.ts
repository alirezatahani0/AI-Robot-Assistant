import { Body, Controller, Get, Headers, HttpStatus, Inject, Post, Res } from "@nestjs/common";
import type { Response } from "express";

import { config } from "../config.js";
import { EvesService } from "../eves/eves.service.js";
import { sessionOk } from "../session-auth.js";
import { listModes } from "./modes.js";

const EVENTS = new Set(["win", "deal_won", "rejection"]);

@Controller("api/coach")
export class CoachController {
  constructor(@Inject(EvesService) private readonly eves: EvesService) {}

  private coach() {
    return this.eves.defaultEve().coach;
  }

  @Get()
  summary() {
    const coach = this.coach();
    return {
      mode: coach.currentMode().id,
      modes: listModes().map((mode) => ({ id: mode.id, name: mode.name, summary: mode.summary })),
      score: coach.scoreSummary(),
      usage: coach.usageSummary(config.priceInPerMillion, config.priceOutPerMillion),
      counts: {
        memories: coach.memories().length,
        openDeals: coach.pipelineList().length,
        staleDeals: coach.pipelineStale(7).length,
        anniversariesSoon: coach.anniversariesDue(7).length,
      },
      proactive: coach.proactive(),
    };
  }

  @Post("mode")
  mode(@Body() body: { mode?: unknown }, @Res() res: Response) {
    const mode = this.coach().setMode(body?.mode);
    if (!mode) {
      res.status(HttpStatus.BAD_REQUEST).json({ ok: false, error: "unknown mode" });
      return;
    }
    res.json({ ok: true, mode: mode.id });
  }

  @Post("proactive")
  proactive(@Body() body: { on?: unknown }, @Res() res: Response) {
    this.coach().setProactive(body?.on === true);
    res.json({ ok: true, proactive: this.coach().proactive() });
  }

  /** A CRM or a script can call this when something good happens, for example a closed deal. */
  @Post("event")
  event(
    @Body() body: { type?: unknown; account?: unknown },
    @Headers("x-eve-session") session: string | undefined,
    @Res() res: Response,
  ) {
    if (!sessionOk(session)) {
      res.status(HttpStatus.UNAUTHORIZED).json({ ok: false, error: "Eve session required" });
      return;
    }
    const type = typeof body?.type === "string" ? body.type : "";
    if (!EVENTS.has(type)) {
      res.status(HttpStatus.BAD_REQUEST).json({ ok: false, error: "type must be win, deal_won, or rejection" });
      return;
    }
    const coach = this.coach();
    const account = typeof body.account === "string" ? body.account : "";
    const result = coach.scoreAdd(type === "deal_won" ? "deal" : (type as "win" | "rejection"), undefined, account || "webhook");
    if (type === "deal_won" && account) coach.pipelineUpdate(account, "won");
    res.json({ ok: true, ...result });
  }
}
