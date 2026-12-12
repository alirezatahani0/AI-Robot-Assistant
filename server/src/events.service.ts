import { Injectable } from "@nestjs/common";
import type { Response } from "express";

@Injectable()
export class EventsService {
  private readonly clients = new Set<Response>();

  add(client: Response): void {
    this.clients.add(client);
  }

  remove(client: Response): void {
    this.clients.delete(client);
  }

  broadcast(payload: Record<string, unknown>): void {
    const line = `data: ${JSON.stringify(payload)}\n\n`;
    for (const client of this.clients) client.write(line);
  }

  closeAll(): void {
    for (const client of this.clients) client.end();
    this.clients.clear();
  }
}
