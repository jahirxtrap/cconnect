import { connectionFailureText, type ConnectionFailure, type ConnectionsState } from "$lib/data/connectionModels";
import { GatedRequest } from "$lib/data/gatedRequest.svelte";
import type { KeyGate } from "$lib/data/keyGate.svelte";
import { paneSections, type PaneSectionId } from "$lib/data/paneSections";
import { backend } from "$lib/services/backend.svelte";
import { connections } from "$lib/services/connections.svelte";
import { createConnectionsApi, type ConnectionOutcome, type ConnectionsApi } from "$lib/services/connectionsApi";

type Change = (api: ConnectionsApi, key: string) => Promise<ConnectionOutcome<ConnectionsState>>;

export class ConnectionChange extends GatedRequest<ConnectionFailure> {
  readonly api = createConnectionsApi(() => this.profile);

  constructor(gate: KeyGate) {
    super(gate, backend.active, connectionFailureText);
  }

  async change(change: Change): Promise<boolean> {
    const result = await this.hold((key) => change(this.api, key));
    if (result.ok) connections.adopt(this.profile, result.value);
    return result.ok;
  }

  async save(section: PaneSectionId, change: Change): Promise<boolean> {
    const saved = await this.change(change);
    if (saved) paneSections.show(section, true);
    return saved;
  }
}
