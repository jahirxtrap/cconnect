import {
  HOST_KEY_CHANGED,
  toConnectionsState,
  type ConnectionsState,
  type ServerSshHost,
} from "$lib/data/connectionModels";
import { keyRefused, type KeyGate } from "$lib/data/keyGate.svelte";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import type { EnvironmentProfile, Profile } from "./backend.svelte";
import { createConnectionsApi, type ConnectionOutcome, type ConnectionsApi } from "./connectionsApi";
import { KeyedStates } from "./keyedStates.svelte";
import type { ReconnectingSocket } from "./socket";
import type { TerminalInfo } from "./terminalApi";

type Trusting = (fingerprint: string) => Promise<boolean>;

class Connections extends KeyedStates<ConnectionsState> {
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

  protected async read(profile: EnvironmentProfile, key: string) {
    const result = await createConnectionsApi(() => profile).state(key);
    return { value: result.ok ? result.value : null, refused: keyRefused(result) };
  }

  /** Asks something of a host, again once the person trusts the key it changed to; null when they do not. */
  async reach<T>(
    profile: Profile,
    host: ServerSshHost,
    trusted: Trusting,
    ask: (api: ConnectionsApi, key: string) => Promise<ConnectionOutcome<T>>,
    gate: KeyGate | null = null,
  ): Promise<ConnectionOutcome<T> | null> {
    const api = createConnectionsApi(() => profile);
    const attempt = (key: string) => ask(api, key);
    const answer = await (gate ? gate.run(attempt, profile) : attempt(securityKeys.keyFor(profile)));
    if (answer.ok || answer.failure?.reason !== HOST_KEY_CHANGED) return answer;
    const fingerprint = answer.failure.detail;
    if (!(await trusted(fingerprint))) return null;
    const key = securityKeys.keyFor(profile);
    const saved = await api.saveHost({ ...host, password: null, trust: fingerprint }, key);
    if (saved.ok) this.adopt(profile, saved.value, key);
    return attempt(key);
  }

  openTerminal(
    profile: Profile,
    host: ServerSshHost,
    size: [number, number],
    trusted: Trusting,
    gate: KeyGate | null = null,
  ): Promise<ConnectionOutcome<TerminalInfo> | null> {
    return this.reach(profile, host, trusted, (api, key) => api.openTerminal(host.id, ...size, key), gate);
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
    const socket = this.follow(profile, "/connections/ws", toConnectionsState, (message) => {
      if (message.type === "viewer") this.#onServer = { ...this.#onServer, [id]: message.on_server === true };
    });
    this.#sockets.set(id, socket);
    return () => {
      if (this.#sockets.get(id) === socket) this.#sockets.delete(id);
      socket.close();
    };
  }
}

export const connections = new Connections();
