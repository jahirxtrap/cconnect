import { connectionFailureText, type ConnectionsState } from "$lib/data/connectionModels";
import { keyRefused, type KeyGate } from "$lib/data/keyGate.svelte";
import { paneSections, type PaneSectionId } from "$lib/data/paneSections";
import { backend } from "$lib/services/backend.svelte";
import { connections } from "$lib/services/connections.svelte";
import { createConnectionsApi, type ConnectionOutcome, type ConnectionsApi } from "$lib/services/connectionsApi";

type Ask<T> = (api: ConnectionsApi, key: string) => Promise<ConnectionOutcome<T>>;

export class ConnectionChange {
  readonly profile = backend.active;
  readonly #api = createConnectionsApi(() => this.profile);
  readonly #gate: KeyGate;
  failure = $state<string | null>(null);
  busy = $state(false);

  constructor(gate: KeyGate) {
    this.#gate = gate;
  }

  async ask<T>(ask: Ask<T>): Promise<T | null> {
    this.failure = null;
    const result = await this.#gate.run((key) => ask(this.#api, key), this.profile);
    if (result.ok) return result.value;
    if (!keyRefused(result)) this.failure = connectionFailureText(result.failure);
    return null;
  }

  async change(ask: Ask<ConnectionsState>): Promise<boolean> {
    const state = await this.ask(ask);
    if (state) connections.adopt(this.profile, state);
    return state !== null;
  }

  async save(section: PaneSectionId, ask: Ask<ConnectionsState>): Promise<boolean> {
    this.busy = true;
    const saved = await this.change(ask);
    this.busy = false;
    if (saved) paneSections.show(section, true);
    return saved;
  }
}
