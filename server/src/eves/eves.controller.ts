import {
  Body,
  Controller,
  Get,
  Inject,
  NotFoundException,
  Param,
  Post,
  Put,
  Query,
  Req,
  Res,
} from "@nestjs/common";
import type { Request, Response } from "express";

import { EventsService } from "../events.service.js";
import type { TraitPatch } from "../personality/types.js";
import { VoiceStatus } from "../voice-status.js";
import { DEFAULT_EVE_ID } from "./registry.js";
import { EvesService } from "./eves.service.js";

@Controller()
export class EvesController {
  constructor(
    @Inject(EvesService) private readonly eves: EvesService,
    @Inject(EventsService) private readonly events: EventsService,
    @Inject(VoiceStatus) private readonly voiceStatus: VoiceStatus,
  ) {}

  @Get("api/health")
  health() {
    return { ok: true };
  }

  @Get("api/eves")
  list() {
    return { eves: this.eves.list() };
  }

  @Get("api/eves/:id")
  one(@Param("id") id: string) {
    const eve = this.eves.get(id);
    if (!eve) throw new NotFoundException("unknown eve");
    return { id: eve.id, name: eve.name, personality: eve.store.current() };
  }

  @Get("api/eves/:id/personality")
  personality(@Param("id") id: string) {
    const eve = this.eves.get(id);
    if (!eve) throw new NotFoundException("unknown eve");
    return eve.store.current();
  }

  @Put("api/eves/:id/personality")
  async update(@Param("id") id: string, @Body() body: { traits?: TraitPatch } & TraitPatch) {
    const profile = await this.eves.updateTraits(id, body.traits ?? body);
    if (!profile) throw new NotFoundException("unknown eve");
    return profile;
  }

  @Post("api/eves/:id/personality/reset")
  async reset(@Param("id") id: string) {
    const profile = await this.eves.reset(id);
    if (!profile) throw new NotFoundException("unknown eve");
    return profile;
  }

  @Get("api/status")
  status() {
    const eve = this.eves.defaultEve();
    return {
      ok: true,
      eveId: eve.id,
      voice: this.voiceStatus.get().voice,
      personality: eve.store.current(),
    };
  }

  @Get("api/personality")
  defaultPersonality() {
    return this.eves.defaultEve().store.current();
  }

  @Put("api/personality")
  async updateDefault(@Body() body: { traits?: TraitPatch } & TraitPatch) {
    const profile = await this.eves.updateTraits(DEFAULT_EVE_ID, body.traits ?? body);
    if (!profile) throw new NotFoundException("unknown eve");
    return profile;
  }

  @Post("api/personality/reset")
  async resetDefault() {
    const profile = await this.eves.reset(DEFAULT_EVE_ID);
    if (!profile) throw new NotFoundException("unknown eve");
    return profile;
  }

  @Get("api/events")
  eventsStream(
    @Query("eve") eveId: string | undefined,
    @Req() req: Request,
    @Res() res: Response,
  ) {
    const eve = this.eves.get(eveId || DEFAULT_EVE_ID);
    if (!eve) throw new NotFoundException("unknown eve");
    res.writeHead(200, {
      "content-type": "text/event-stream",
      "cache-control": "no-cache",
      connection: "keep-alive",
    });
    res.write(`data: ${JSON.stringify({ eveId: eve.id, personality: eve.store.current() })}\n\n`);
    this.events.add(res);
    req.on("close", () => this.events.remove(res));
  }
}
