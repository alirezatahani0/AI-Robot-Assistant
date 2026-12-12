import { Inject, Injectable } from "@nestjs/common";

import { EventsService } from "../events.service.js";
import type { TraitPatch } from "../personality/types.js";
import { VoiceStatus } from "../voice-status.js";
import { EveRegistry } from "./registry.js";

@Injectable()
export class EvesService {
  constructor(
    @Inject(EveRegistry) private readonly registry: EveRegistry,
    @Inject(EventsService) private readonly events: EventsService,
    @Inject(VoiceStatus) private readonly voiceStatus: VoiceStatus,
  ) {
    for (const eve of this.registry.list()) {
      this.registry.get(eve.id)?.store.onChange((personality) => {
        this.events.broadcast({
          eveId: eve.id,
          personality,
          voice: this.voiceStatus.get().voice,
        });
      });
    }
  }

  list() {
    return this.registry.list();
  }

  get(id: string) {
    return this.registry.get(id);
  }

  defaultEve() {
    return this.registry.defaultEve();
  }

  async updateTraits(id: string, traits: TraitPatch) {
    const eve = this.registry.get(id);
    if (!eve) return null;
    const profile = await eve.store.updateTraits(traits);
    this.events.broadcast({
      eveId: eve.id,
      personality: profile,
      voice: this.voiceStatus.get().voice,
    });
    return profile;
  }

  async reset(id: string) {
    const eve = this.registry.get(id);
    if (!eve) return null;
    const profile = await eve.store.reset();
    this.events.broadcast({
      eveId: eve.id,
      personality: profile,
      voice: this.voiceStatus.get().voice,
    });
    return profile;
  }
}
