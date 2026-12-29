import { backend, type Profile } from "$lib/services/backend.svelte";
import { createHttp } from "$lib/services/http";
import { securityKeys } from "./securityKeys.svelte";
import { serverStatus } from "./serverStatus.svelte";

const FORBIDDEN = 403;

interface Answered {
  ok: boolean;
  status: number;
}

export const keyRefused = (result: Answered): boolean => result.status === FORBIDDEN;

/** Only for a route that answers nothing without the key, so its success proves the key and its 403 refuses it. */
export const judgeKey = (profile: Profile, key: string, result: Answered) => {
  if (result.ok || keyRefused(result)) securityKeys.judge(profile, key, result.ok);
};

export const checkKey = async (key: string, profile: Profile = backend.active): Promise<Answered> => {
  const result = await createHttp(() => profile, () => securityKeys.headers(key)).call("GET", "/system/key");
  judgeKey(profile, key, result);
  return result;
};

export type Keyed<R> = (key: string, profile: Profile) => Promise<R>;

export class KeyGate {
  asking = $state(false);
  rejected = $state(false);
  #answer: ((key: string | null) => void) | null = null;
  #offered: string | null = null;

  needsKey(): boolean {
    const active = backend.active;
    return (
      !!serverStatus.version?.gated &&
      (securityKeys.current === "" || (active !== null && securityKeys.unlocked(active) === false))
    );
  }

  offer(key: string) {
    this.#offered = key;
  }

  async run<R extends Answered>(attempt: Keyed<R>, profile: Profile = backend.active): Promise<R> {
    const offered = this.#offered;
    this.#offered = null;
    const first = offered ?? securityKeys.keyFor(profile);
    let result = await attempt(first, profile);
    if (offered !== null && result.ok) securityKeys.setFor(profile, offered);
    if (result.status !== FORBIDDEN || !serverStatus.version?.gated) return result;
    await this.#askUntil(first !== "", async (key) => {
      result = await attempt(key, profile);
      if (result.ok) securityKeys.setFor(profile, key);
      return result.status !== FORBIDDEN;
    });
    return result;
  }

  unlock(opens: Keyed<boolean>, profile: Profile = backend.active): Promise<boolean> {
    return this.#askUntil(false, async (key) => {
      const opened = await opens(key, profile);
      if (opened) securityKeys.setFor(profile, key);
      return opened;
    });
  }

  confirm(key: string) {
    this.#answer?.(key);
  }

  dismiss() {
    const answer = this.#answer;
    this.#close();
    answer?.(null);
  }

  async #askUntil(rejected: boolean, accepts: (key: string) => Promise<boolean>): Promise<boolean> {
    this.rejected = rejected;
    for (;;) {
      const key = await this.#ask();
      if (key === null) return false;
      const accepted = await accepts(key);
      if (accepted) this.#close();
      if (accepted || !this.asking) return accepted;
      this.rejected = true;
    }
  }

  #ask(): Promise<string | null> {
    this.asking = true;
    return new Promise((resolve) => (this.#answer = resolve));
  }

  #close() {
    this.asking = false;
    this.rejected = false;
    this.#answer = null;
  }
}
