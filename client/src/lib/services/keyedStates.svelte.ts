import { untrack } from "svelte";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { backend, type EnvironmentProfile, type Profile } from "./backend.svelte";
import { ReconnectingSocket, type SocketHandlers } from "./socket";

interface Reading<T> {
  value: T | null;
  refused: boolean;
}

type Message = Parameters<SocketHandlers["onMessage"]>[0];

const slotOf = (profile: EnvironmentProfile, key = securityKeys.keyFor(profile)) => `${profile.id}|${key}`;

export abstract class KeyedStates<T> {
  #states = $state<Record<string, T>>({});
  #refused = $state<Record<string, boolean>>({});
  #failed = $state<Record<string, boolean>>({});

  protected abstract read(profile: EnvironmentProfile, key: string): Promise<Reading<T>>;

  stateOf(profile: Profile): T | null {
    if (!profile) return null;
    const slot = slotOf(profile);
    const stale = this.#refused[slot] === true && securityKeys.unlocked(profile) !== false;
    return stale ? null : (this.#states[slot] ?? null);
  }

  failed(profile: Profile): boolean {
    return profile ? this.#failed[profile.id] === true : false;
  }

  adopt(profile: Profile, state: T, key = securityKeys.keyFor(profile)) {
    if (profile) this.#keep(slotOf(profile, key), { value: state, refused: false });
  }

  async refresh(profile: Profile = backend.active, key = securityKeys.keyFor(profile)): Promise<boolean> {
    if (!profile) return false;
    untrack(() => this.#fail(profile, false));
    const reading = await this.read(profile, key);
    this.#keep(slotOf(profile, key), reading);
    this.#fail(profile, reading.value === null && !reading.refused);
    return !reading.refused;
  }

  protected amend(profile: Profile, change: (state: T) => T) {
    const current = this.stateOf(profile);
    if (profile && current) this.#states = { ...this.#states, [slotOf(profile)]: change(current) };
  }

  protected follow(
    profile: EnvironmentProfile,
    path: string,
    parse: (message: Message) => T,
    other: (message: Message) => void = () => {},
  ): ReconnectingSocket {
    const key = securityKeys.keyFor(profile);
    const socket = new ReconnectingSocket(
      path,
      {
        onOpen: () => socket.send({ key }),
        onMessage: (message) => (message.type === "state" ? this.adopt(profile, parse(message), key) : other(message)),
      },
      () => profile,
    );
    socket.connect();
    return socket;
  }

  #keep(slot: string, { value, refused }: Reading<T>) {
    untrack(() => {
      if (value !== null) this.#states = { ...this.#states, [slot]: value };
      if (value !== null || refused) this.#refused = { ...this.#refused, [slot]: refused };
    });
  }

  #fail(profile: EnvironmentProfile, failed: boolean) {
    this.#failed = { ...this.#failed, [profile.id]: failed };
  }
}
