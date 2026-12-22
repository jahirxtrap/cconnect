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
import { createConnectionsApi, type ConnectionOutcome, type ConnectionsApi } from "./connectionsApi";
import { ReconnectingSocket } from "./socket";
import type { TerminalInfo } from "./terminalApi";

type Trusting = (fingerprint: string) => Promise<boolean>;

const slotOf = (profile: Profile, key = securityKeys.keyFor(profile)) => [profile?.id ?? "", key].join("|");

class Connections {
  #states = $state<Record<string, ConnectionsState>>({});
  #refused = $state<Record<string, boolean>>({});
  #failed = $state<Record<string, boolean>>({});
  #opened = $state<Record<string, string | null>>({});
  #onServer = $state<Record<string, boolean>>({});
  #sockets = new Map<string, ReconnectingSocket>();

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

  /** Asks something of a host, again once the person trusts the key it changed to; null when they do not. */
  async reach<T>(
    profile: Profile,
    host: ServerSshHost,
    trusted: Trusting,
    ask: (api: ConnectionsApi, key: string) => Promise<ConnectionOutcome<T>>,
  ): Promise<ConnectionOutcome<T> | null> {
    const key = securityKeys.keyFor(profile);
    const api = createConnectionsApi(() => profile);
    const answer = await ask(api, key);
    if (answer.ok || answer.failure?.reason !== HOST_KEY_CHANGED) return answer;
    const fingerprint = answer.failure.detail;
    if (!(await trusted(fingerprint))) return null;
    const saved = await api.saveHost({ ...host, password: null, trust: fingerprint }, key);
    if (saved.ok) this.adopt(profile, saved.value, key);
    return ask(api, key);
  }

  openTerminal(
    profile: Profile,
    host: ServerSshHost,
    size: [number, number],
    trusted: Trusting,
  ): Promise<ConnectionOutcome<TerminalInfo> | null> {
    return this.reach(profile, host, trusted, (api, key) => api.openTerminal(host.id, ...size, key));
  }

  /** Whether the app runs on the machine of the server, whose ports it already reaches. */
  onServer(profile: Profile): boolean {
    return profile ? this.#onServer[profile.id] === true : false;
  }

  readPorts(profile: Profile) {
    if (profile) this.#sockets.get(profile.id)?.send({ read: "ports" });
  }

  connect(profile: Profile): () => void {
    if (!profile) return () => {};
    const { id } = profile;
    const key = securityKeys.keyFor(profile);
    const socket = new ReconnectingSocket(
      "/connections/ws",
      {
        onOpen: () => socket.send({ key }),
        onMessage: (message) => {
          if (message.type === "state") this.adopt(profile, toConnectionsState(message), key);
          else if (message.type === "viewer") this.#onServer = { ...this.#onServer, [id]: message.on_server === true };
        },
      },
      () => profile,
    );
    this.#sockets.set(id, socket);
    socket.connect();
    return () => {
      if (this.#sockets.get(id) === socket) this.#sockets.delete(id);
      socket.close();
    };
  }
}

export const connections = new Connections();
