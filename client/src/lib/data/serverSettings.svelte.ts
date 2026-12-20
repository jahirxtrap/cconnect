import { untrack } from "svelte";
import { loads } from "$lib/data/inflight";
import { serverDefaults } from "$lib/data/serverDefaults.svelte";
import { backend, type Profile } from "$lib/services/backend.svelte";
import { capabilitiesApi, type Capabilities } from "$lib/services/capabilitiesApi";
import { settingsApi, type SettingsPatch, type SettingsSnapshot } from "$lib/services/settingsApi";

interface KnownServer {
  capabilities: Capabilities;
  snapshot: SettingsSnapshot;
}

class ServerSettings {
  snapshot = $state<SettingsSnapshot | null>(null);
  capabilities = $state<Capabilities | null>(null);
  loading = $state(true);
  #loadedFor = $state<string | null>(null);
  #requested: string | null | undefined = undefined;
  #inflight: Promise<void> = Promise.resolve();
  #known = new Map<string, KnownServer>();

  get ready() {
    return this.snapshot !== null;
  }

  capabilitiesFor(profile: Profile | null): Capabilities | null | undefined {
    return profile && this.#loadedFor === profile.id ? this.capabilities : undefined;
  }

  remember(profile: Profile, account: string, capabilities: Capabilities, snapshot: SettingsSnapshot) {
    if (!profile) return;
    for (const name of new Set([account, capabilities.defaults.account])) this.#known.set(`${profile.id}|${name}`, { capabilities, snapshot });
  }

  knownFor(profile: Profile | null, account: string): KnownServer | null {
    if (!profile) return null;
    const remembered = this.#known.get(`${profile.id}|${account}`);
    if (remembered) return remembered;
    const capabilities = this.capabilitiesFor(profile);
    const snapshot = this.snapshot;
    if (!capabilities || !snapshot || (account && account !== capabilities.defaults.account)) return null;
    return { capabilities, snapshot };
  }

  async settledCapabilitiesFor(profile: Profile | null): Promise<Capabilities | null | undefined> {
    this.ensure();
    await this.#inflight;
    return this.capabilitiesFor(profile);
  }

  load() {
    this.#inflight = this.#load();
    return loads.track(this.#inflight);
  }

  async #load() {
    const profile = backend.active?.id ?? null;
    this.#requested = profile;
    this.loading = true;
    if (!backend.configured) {
      this.snapshot = null;
      this.capabilities = null;
      this.#loadedFor = null;
      this.loading = false;
      return;
    }
    const capabilities = await capabilitiesApi.capabilities();
    if (this.#requested !== profile) return;
    this.capabilities = capabilities;
    this.#loadedFor = profile;
    const snapshot = await settingsApi.get();
    if (this.#requested !== profile) return;
    this.snapshot = snapshot;
    this.loading = false;
  }

  ensure() {
    const profile = backend.active?.id ?? null;
    if (this.#requested === profile && untrack(() => this.snapshot !== null || this.loading)) return;
    untrack(() => void this.load());
  }

  async update(patch: SettingsPatch) {
    const result = await settingsApi.update(patch);
    if (result) this.snapshot = result;
    return result;
  }

  adopt(profile: Profile, snapshot: SettingsSnapshot) {
    if (!profile || profile.id !== this.#loadedFor) return;
    this.snapshot = snapshot;
    serverDefaults.bump();
  }
}

export const serverSettings = new ServerSettings();
