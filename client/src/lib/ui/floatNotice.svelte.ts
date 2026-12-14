import { MILLIS_PER_SECOND } from "$lib/data/time";

const SHOWN_SECONDS = 6;

interface FloatOffer {
  id: number;
  text: string;
  undo: (() => unknown) | null;
}

class FloatNotice {
  current = $state<FloatOffer | null>(null);
  #timer: ReturnType<typeof setTimeout> | null = null;
  #next = 0;

  tell(text: string) {
    this.#show(text, null);
  }

  undoable(text: string, undo: () => unknown) {
    this.#show(text, undo);
  }

  undo() {
    const offer = this.current;
    this.dismiss();
    offer?.undo?.();
  }

  dismiss() {
    this.#stop();
    this.current = null;
  }

  #show(text: string, undo: (() => unknown) | null) {
    this.#stop();
    this.current = { id: ++this.#next, text, undo };
    this.#timer = setTimeout(() => this.dismiss(), SHOWN_SECONDS * MILLIS_PER_SECOND);
  }

  #stop() {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = null;
  }
}

export const floatNotice = new FloatNotice();
