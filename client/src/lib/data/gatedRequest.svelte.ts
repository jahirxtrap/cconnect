import type { Profile } from "$lib/services/backend.svelte";
import type { Outcome } from "$lib/services/http";
import { keyRefused, type Keyed, type KeyGate } from "./keyGate.svelte";

export class GatedRequest<F> {
  readonly profile: Profile;
  readonly #gate: KeyGate;
  readonly #textOf: (failure: F | null) => string;
  busy = $state(false);
  failure = $state<string | null>(null);

  constructor(gate: KeyGate, profile: Profile, textOf: (failure: F | null) => string) {
    this.#gate = gate;
    this.profile = profile;
    this.#textOf = textOf;
  }

  async ask<T>(attempt: Keyed<Outcome<T, F>>): Promise<Outcome<T, F>> {
    this.failure = null;
    const result = await this.#gate.run(attempt, this.profile);
    if (!result.ok && !keyRefused(result)) this.failure = this.#textOf(result.failure);
    return result;
  }

  async hold<T>(attempt: Keyed<Outcome<T, F>>): Promise<Outcome<T, F>> {
    this.busy = true;
    const result = await this.ask(attempt);
    this.busy = false;
    return result;
  }
}
