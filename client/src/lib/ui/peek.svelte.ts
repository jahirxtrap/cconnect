import { NOTICE_MS } from "./motion";

export class Peek {
  shown = $state(false);
  #timer: ReturnType<typeof setTimeout> | null = null;

  show() {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.shown = true;
    this.#timer = setTimeout(() => {
      this.#timer = null;
      this.shown = false;
    }, NOTICE_MS);
  }
}
