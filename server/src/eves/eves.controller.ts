import {
  Body,
  Controller,
  Get,
  Inject,
  InternalServerErrorException,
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
import { ExecutorHub } from "../executor.hub.js";
import { RobotHub } from "../robot-hub.js";
import { VoiceStatus } from "../voice-status.js";
import { HeardLog } from "../heard-log.js";
import { InstructionLog } from "../instruction-log.js";
import { DEFAULT_EVE_ID } from "./registry.js";
import { EvesService } from "./eves.service.js";

@Controller()
export class EvesController {
  constructor(
    @Inject(EvesService) private readonly eves: EvesService,
    @Inject(EventsService) private readonly events: EventsService,
    @Inject(VoiceStatus) private readonly voiceStatus: VoiceStatus,
    @Inject(RobotHub) private readonly robotHub: RobotHub,
    @Inject(ExecutorHub) private readonly executorHub: ExecutorHub,
    @Inject("MONGO_PING") private readonly mongoPing: () => Promise<boolean>,
    @Inject(InstructionLog) private readonly instructionLog: InstructionLog,
    @Inject(HeardLog) private readonly heardLog: HeardLog,
  ) {}

  @Get("api/health")
  async health() {
    const mongo = await this.mongoPing();
    return { ok: mongo, mongo };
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

  @Get("api/eves/:id/instructions")
  instructions(@Param("id") id: string) {
    const eve = this.eves.get(id);
    if (!eve) throw new NotFoundException("unknown eve");
    return { logs: this.instructionLog.list(id) };
  }

  @Get("api/eves/:id/heard")
  heard(@Param("id") id: string) {
    const eve = this.eves.get(id);
    if (!eve) throw new NotFoundException("unknown eve");
    return { logs: this.heardLog.list(id) };
  }

  @Get("api/eves/:id/personality")
  personality(@Param("id") id: string) {
    const eve = this.eves.get(id);
    if (!eve) throw new NotFoundException("unknown eve");
    return eve.store.current();
  }

  @Put("api/eves/:id/personality")
  async update(@Param("id") id: string, @Body() body: { traits?: TraitPatch } & TraitPatch) {
    try {
      const profile = await this.eves.updateTraits(id, body.traits ?? body);
      if (!profile) throw new NotFoundException("unknown eve");
      return profile;
    } catch (err) {
      if (err instanceof NotFoundException) throw err;
      throw new InternalServerErrorException("personality save failed");
    }
  }

  @Post("api/eves/:id/personality/reset")
  async reset(@Param("id") id: string) {
    try {
      const profile = await this.eves.reset(id);
      if (!profile) throw new NotFoundException("unknown eve");
      return profile;
    } catch (err) {
      if (err instanceof NotFoundException) throw err;
      throw new InternalServerErrorException("personality save failed");
    }
  }

  @Get("api/status")
  status() {
    const eve = this.eves.defaultEve();
    return {
      ok: true,
      eveId: eve.id,
      voice: this.voiceStatus.get().voice,
      robot: this.robotHub.status(),
      executor: this.executorHub.info(),
      personality: eve.store.current(),
    };
  }

  @Get("api/personality")
  defaultPersonality() {
    return this.eves.defaultEve().store.current();
  }

  @Put("api/personality")
  async updateDefault(@Body() body: { traits?: TraitPatch } & TraitPatch) {
    try {
      const profile = await this.eves.updateTraits(DEFAULT_EVE_ID, body.traits ?? body);
      if (!profile) throw new NotFoundException("unknown eve");
      return profile;
    } catch (err) {
      if (err instanceof NotFoundException) throw err;
      throw new InternalServerErrorException("personality save failed");
    }
  }

  @Post("api/personality/reset")
  async resetDefault() {
    try {
      const profile = await this.eves.reset(DEFAULT_EVE_ID);
      if (!profile) throw new NotFoundException("unknown eve");
      return profile;
    } catch (err) {
      if (err instanceof NotFoundException) throw err;
      throw new InternalServerErrorException("personality save failed");
    }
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
