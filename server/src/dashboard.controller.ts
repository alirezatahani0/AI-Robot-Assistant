import { Controller, Get, Header, Inject, NotFoundException, Param } from "@nestjs/common";
import { readFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { EvesService } from "./eves/eves.service.js";

const PUBLIC_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "public");

@Controller()
export class DashboardController {
  constructor(@Inject(EvesService) private readonly eves: EvesService) {}

  @Get(["/", "/index.html"])
  @Header("content-type", "text/html; charset=utf-8")
  home() {
    return readFile(join(PUBLIC_DIR, "index.html"), "utf8");
  }

  @Get("dash.css")
  @Header("content-type", "text/css; charset=utf-8")
  css() {
    return readFile(join(PUBLIC_DIR, "dash.css"), "utf8");
  }

  @Get("nav.js")
  @Header("content-type", "text/javascript; charset=utf-8")
  nav() {
    return readFile(join(PUBLIC_DIR, "nav.js"), "utf8");
  }

  @Get(["dashboards/:id/instructions", "dashboards/:id/logs/instructions"])
  @Header("content-type", "text/html; charset=utf-8")
  instructions(@Param("id") id: string) {
    if (!this.eves.get(id)) throw new NotFoundException("unknown eve");
    return readFile(join(PUBLIC_DIR, "instructions.html"), "utf8");
  }

  @Get("dashboards/:id/logs/heard")
  @Header("content-type", "text/html; charset=utf-8")
  heard(@Param("id") id: string) {
    if (!this.eves.get(id)) throw new NotFoundException("unknown eve");
    return readFile(join(PUBLIC_DIR, "heard.html"), "utf8");
  }

  @Get("dashboards/:id")
  @Header("content-type", "text/html; charset=utf-8")
  dashboard(@Param("id") id: string) {
    if (!this.eves.get(id)) throw new NotFoundException("unknown eve");
    return readFile(join(PUBLIC_DIR, "index.html"), "utf8");
  }
}
