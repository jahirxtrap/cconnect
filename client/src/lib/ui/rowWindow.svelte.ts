import { untrack } from "svelte";

const FIRST_ROWS = 48;
const SCREENS = 3;

export class RowWindow {
  #count: () => number;
  #first = $state(0);
  #span = $state(FIRST_ROWS);
  #height = $state(0);
  #scroller: HTMLElement | null = null;
  #offset = 0;

  constructor(count: () => number) {
    this.#count = count;
  }

  get start(): number {
    return Math.min(this.#first, this.#count());
  }

  get end(): number {
    return Math.min(this.#count(), this.#first + this.#span);
  }

  get style(): string {
    return `padding-top: ${this.start * this.#height}px; padding-bottom: ${(this.#count() - this.end) * this.#height}px`;
  }

  slice = <T>(items: readonly T[]): T[] => items.slice(this.start, this.end);

  show(index: number) {
    const scroller = this.#scroller;
    if (!scroller) return;
    const top = this.#offset + index * this.#height;
    const spare = scroller.clientHeight - this.#height;
    if (top < scroller.scrollTop + this.#offset || top > scroller.scrollTop + spare) scroller.scrollTop = top - spare / 2;
  }

  track = (node: HTMLElement) => {
    const scroller = node.parentElement;
    if (!scroller) return;
    this.#scroller = scroller;
    const place = () => {
      const height = this.#height;
      if (!height) return;
      const view = scroller.clientHeight;
      this.#first = Math.max(0, Math.floor((scroller.scrollTop - this.#offset - view) / height));
      this.#span = Math.ceil((view * SCREENS) / height) + 1;
    };
    const measure = () => {
      const rows = node.children;
      if (rows.length) {
        const first = rows[0].getBoundingClientRect();
        const last = rows[rows.length - 1].getBoundingClientRect();
        this.#height = (last.bottom - first.top) / rows.length;
      }
      this.#offset = node.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop;
      place();
    };
    untrack(measure);
    const sized = new ResizeObserver(measure);
    sized.observe(node);
    sized.observe(scroller);
    scroller.addEventListener("scroll", place, { passive: true });
    return () => {
      sized.disconnect();
      scroller.removeEventListener("scroll", place);
      this.#scroller = null;
    };
  };
}
