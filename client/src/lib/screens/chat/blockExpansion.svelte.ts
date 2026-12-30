export type BlockKey = number | string;

export class BlockExpansion {
  #open = $state<Record<BlockKey, boolean>>({});

  get open(): Readonly<Record<BlockKey, boolean>> {
    return this.#open;
  }

  isOpen(key: BlockKey, unset = false) {
    return this.#open[key] ?? unset;
  }

  set(key: BlockKey, open: boolean) {
    this.#open[key] = open;
  }

  toggle(key: BlockKey, unset = false) {
    this.set(key, !this.isOpen(key, unset));
  }

  hold(key: BlockKey, open: boolean) {
    this.#open[key] ??= open;
  }

  clear() {
    this.#open = {};
  }
}
