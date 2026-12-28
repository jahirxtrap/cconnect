import { untrack } from "svelte";

export interface BackPull {
  progress: number;
  side: 1 | -1;
}

export type Layer = object;

class ScreenLayers {
  pull = $state.raw<BackPull | null>(null);
  #stack = $state.raw<Layer[]>([]);

  readonly top = $derived(this.#stack.at(-1) ?? null);

  enter(): Layer {
    const layer = {};
    untrack(() => (this.#stack = [...this.#stack, layer]));
    return layer;
  }

  leave(layer: Layer) {
    if (untrack(() => this.top) === layer) this.pull = null;
    this.#stack = untrack(() => this.#stack).filter((item) => item !== layer);
  }
}

export const screenLayers = new ScreenLayers();
