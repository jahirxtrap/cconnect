import { untrack } from "svelte";
import {
  HOST_KEY_CHANGED,
  toConnectionsState,
  type ConnectionsState,
  type ServerSshHost,
} from "$lib/data/connectionModels";
import { keyRefused } from "$lib/data/keyGate.svelte";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { backend, type Profile } from "./backend.svelte";
import { createConnectionsApi, type ConnectionOutcome } from "./connectionsApi";
import { ReconnectingSocket } from "./socket";
import type { TerminalInfo } from "./terminalApi";

const slotOf = (profile: Profile, key = securityKeys.keyFor(profile)) => [profile?.id ?? "", key].join("|");

class Connections {
  #states = $state<Record<string, ConnectionsState>>({});
  #refused = $state<Record<string, boolean>>({});
  #failed = $state<Record<string, boolean>>({});
  #opened = $state<Record<string, string | null>>({});

  openedOf(profile: Profile): string | null {
    return profile ? (this.#opened[profile.id] ?? null) : null;
  }

  openedHostOf(profile: Profile): ServerSshHost | null {
    const opened = this.openedOf(profile);
    return this.stateOf(profile)?.hosts.find((host) => host.id === opened) ?? null;
  }

  open(profile: Profile, hostId: string | null) {
    if (profile) this.#opened = { ...this.#opened, [profile.id]: hostId };
  }

  stateOf(profile: Profile): ConnectionsState | null {
    if (!profile) return null;
    const slot = slotOf(profile);
    const stale = this.#refused[slot] === true && securityKeys.unlocked(profile) !== false;
    return stale ? null : (this.#states[slot] ?? null);
  }

  failed(profile: Profile): boolean {
    return profile ? this.#failed[profile.id] === true : false;
  }

  adopt(profile: Profile, state: ConnectionsState, key = securityKeys.keyFor(profile)) {
    if (!profile) return;
    const slot = slotOf(profile, key);
    this.#states = { ...untrack(() => this.#states), [slot]: state };
    this.#refused = { ...untrack(() => this.#refused), [slot]: false };
  }

  async refresh(profile: Profile = backend.active, key = securityKeys.keyFor(profile)): Promise<boolean> {
    if (!profile) return false;
    untrack(() => (this.#failed = { ...this.#failed, [profile.id]: false }));
    const result = await createConnectionsApi(() => profile).state(key);
    const refused = keyRefused(result);
    if (result.ok) this.adopt(profile, result.value, key);
    else if (refused) this.#refused = { ...this.#refused, [slotOf(profile, key)]: true };
    this.#failed = { ...this.#failed, [profile.id]: !result.ok && !refused };
    return !refused;
  }

  async openTerminal(
    profile: Profile,
    host: ServerSshHost,
    size: [number, number],
    trusted: (fingerprint: string) => Promise<boolean>,
  ): Promise<ConnectionOutcome<TerminalInfo> | null> {
    const key = securityKeys.keyFor(profile);
    const api = createConnectionsApi(() => profile);
    let opened = await api.openTerminal(host.id, ...size, key);
    if (!opened.ok && opened.failure?.reason === HOST_KEY_CHANGED) {
      if (!(await trusted(opened.failure.detail))) return null;
      const saved = await api.saveHost({ ...host, password: null, trust: true }, key);
      if (saved.ok) this.adopt(profile, saved.value, key);
      opened = await api.openTerminal(host.id, ...size, key);
    }
    return opened;
  }

  connect(profile: Profile): () => void {
    if (!profile) return () => {};
    const key = securityKeys.keyFor(profile);
    const socket = new ReconnectingSocket(
      "/connections/ws",
      {
        onOpen: () => socket.send({ key }),
        onMessage: (message) => {
          if (message.type === "state") this.adopt(profile, toConnectionsState(message), key);
        },
      },
      () => profile,
    );
    socket.connect();
    return () => socket.close();
  }
}

export const connections = new Connections();
