import { checkKey, KeyGate } from "$lib/data/keyGate.svelte";
import { permissionWarning } from "./permissionStyle";

export class PermissionChange {
  readonly gate = new KeyGate();
  readonly #apply: (mode: string) => void;
  confirming = $state<{ mode: string; warning: string } | null>(null);

  constructor(apply: (mode: string) => void) {
    this.#apply = apply;
  }

  get open(): boolean {
    return this.confirming !== null || this.gate.asking;
  }

  pick(mode: string, current: string) {
    const warning = permissionWarning(mode, current);
    if (warning) this.confirming = { mode, warning };
    else this.#apply(mode);
  }

  async confirm() {
    const mode = this.confirming?.mode;
    this.confirming = null;
    if (mode !== undefined && (await this.gate.run((key) => checkKey(key))).ok) this.#apply(mode);
  }
}
