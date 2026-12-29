import { backend, type Profile } from "$lib/services/backend.svelte";
import type { Outcome } from "$lib/services/http";
import { keyRefused, type KeyGate } from "./keyGate.svelte";

type Attempt<T, F> = (key: string) => Promise<Outcome<T, F>>;

export class GatedRequest<F> {
  readonly profile: Profile;
  readonly #gate: KeyGate;
  readonly #textOf: (failure: F | null) => string;
  busy = $state(false);
  failure = $state<string | null>(null);

  constructor(gate: KeyGate, textOf: (failure: F | null) => string, profile: Profile = backend.active) {
    this.profile = profile;
    this.#gate = gate;
    this.#textOf = textOf;
  }

  async ask<T>(attempt: Attempt<T, F>): Promise<Outcome<T, F>> {
    this.failure = null;
    const result = await this.#gate.run(attempt, this.profile);
    if (!result.ok && !keyRefused(result)) this.failure = this.#textOf(result.failure);
    return result;
  }

  async hold<T>(attempt: Attempt<T, F>): Promise<Outcome<T, F>> {
    this.busy = true;
    const result = await this.ask(attempt);
    this.busy = false;
    return result;
  }
}
