import { profileKey, type Profile } from "$lib/services/backend.svelte";
import type { PluginFinished, PluginUpdate } from "$lib/services/claudeApi";

export interface PluginsFinished {
  count: number;
  held: boolean;
  last: PluginFinished[];
}

const NONE: PluginsFinished = { count: 0, held: false, last: [] };

class PluginUpdates {
  #byProfile = $state<Record<string, Record<string, PluginUpdate>>>({});
  #markets = $state<Record<string, Record<string, PluginUpdate>>>({});
  #finished = $state<Record<string, PluginsFinished>>({});
  #told = new Map<string, number>();

  of(profile: Profile | null): Record<string, PluginUpdate> {
    return profile ? (this.#byProfile[profileKey(profile)] ?? {}) : {};
  }

  marketsOf(profile: Profile | null): Record<string, PluginUpdate> {
    return profile ? (this.#markets[profileKey(profile)] ?? {}) : {};
  }

  adoptMarkets(profile: Profile, markets: Record<string, PluginUpdate>) {
    this.#markets[profileKey(profile)] = markets;
  }

  finishedOf(profile: Profile | null): PluginsFinished {
    return profile ? (this.#finished[profileKey(profile)] ?? NONE) : NONE;
  }

  /** Whether the last updates held a reload that nobody was told about yet; asking counts as telling. */
  takeHeld(profile: Profile | null): boolean {
    const { count, held } = this.finishedOf(profile);
    const key = profileKey(profile);
    if (!held || this.#told.get(key) === count) return false;
    this.#told.set(key, count);
    return true;
  }

  adopt(profile: Profile, updates: Record<string, PluginUpdate>, finished: PluginFinished[] = []) {
    const key = profileKey(profile);
    this.#byProfile[key] = updates;
    if (finished.length) {
      const before = this.#finished[key] ?? NONE;
      this.#finished[key] = { count: before.count + 1, held: finished.some((item) => item.held), last: finished };
    }
  }
}

export const pluginUpdates = new PluginUpdates();
