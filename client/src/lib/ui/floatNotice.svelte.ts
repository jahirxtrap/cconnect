import { MILLIS_PER_SECOND } from "$lib/data/time";
import { t } from "$lib/i18n/index.svelte";

export const NOTICE_SHOWN_MS = 6 * MILLIS_PER_SECOND;

interface FloatAction {
  label: string;
  run: () => unknown;
}

interface FloatOffer {
  id: number;
  text: string;
  action: FloatAction | null;
}

class FloatNotice {
  current = $state<FloatOffer | null>(null);
  #timer: ReturnType<typeof setTimeout> | null = null;
  #next = 0;

  tell(text: string, action: FloatAction | null = null) {
    this.#stop();
    this.current = { id: ++this.#next, text, action };
    this.#timer = setTimeout(() => this.dismiss(), NOTICE_SHOWN_MS);
  }

  undoable(text: string, undo: () => unknown) {
    this.tell(text, { label: t("UNDO"), run: undo });
  }

  act() {
    const offer = this.current;
    this.dismiss();
    offer?.action?.run();
  }

  dismiss() {
    this.#stop();
    this.current = null;
  }

  #stop() {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = null;
  }
}

export const floatNotice = new FloatNotice();
