import { untrack } from "svelte";

export interface BackPull {
  progress: number;
  side: 1 | -1;
  released: boolean;
}

export type Layer = object;

class ScreenLayers {
  started = false;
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

  follow(progress: number, side: 1 | -1) {
    this.pull = { progress, side, released: false };
  }

  release() {
    if (this.pull) this.pull = { ...this.pull, progress: 0, released: true };
  }
}

export const screenLayers = new ScreenLayers();
