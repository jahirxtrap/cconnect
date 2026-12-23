import { afterPaint } from "$lib/platform/afterPaint";

class LeavingTab {
  id = $state<string | null>(null);
  next = $state<string | null>(null);
  #turn = 0;

  /** Marks the tab being picked at once and shows it when that mark is on screen. */
  goTo(from: string | null, next: string, show: () => void) {
    if (from === next) return show();
    const turn = ++this.#turn;
    this.id = from;
    this.next = next;
    afterPaint(() => {
      if (turn !== this.#turn) return;
      show();
      this.id = null;
      this.next = null;
    });
  }
}

export const leavingTab = new LeavingTab();
