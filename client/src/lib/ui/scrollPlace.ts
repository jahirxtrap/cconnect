import { untrack } from "svelte";

const END_SLACK = 4;
const SEEN_SLACK = 1;

interface Following {
  follow: boolean;
}

type Spot = () => number | null;

export class ScrollPlace {
  readonly #state: Following | null;
  #node: HTMLElement | null = null;
  #height = 0;
  #seen = 0;
  #held: Spot | null = null;
  #shown: Element | null = null;
  #byHand = false;

  constructor(state: Following | null = null) {
    this.#state = state;
  }

  get byHand(): boolean {
    return this.#byHand;
  }

  get room(): number {
    return this.#node ? this.#node.scrollHeight - this.#node.clientHeight : 0;
  }

  get left(): number {
    return this.#node ? this.room - this.#node.scrollTop : 0;
  }

  get atEnd(): boolean {
    return this.left <= END_SLACK;
  }

  moveTo(top: number) {
    this.#held = null;
    this.#place(top);
  }

  moveToEnd() {
    this.moveTo(this.#node?.scrollHeight ?? 0);
  }

  hold(spot: Spot) {
    this.#held = spot;
    this.#place(spot());
  }

  show(row: Element) {
    const leftBehind = this.#byHand && this.#centerOf(this.#shown) !== null && this.#centerOf(row) !== null;
    this.#shown = row;
    if (!leftBehind) this.hold(() => this.#centerOf(row));
  }

  shift(distance: number) {
    if (this.#held) this.#place(this.#held());
    else if (this.#node) this.moveTo(this.#node.scrollTop + distance);
  }

  readonly keep = (node: HTMLElement) => {
    this.#node = node;
    this.#height = node.clientHeight;
    this.#seen = node.scrollTop;
    untrack(() => this.#anchor());
    const sizes = new ResizeObserver(() => this.#settle());
    sizes.observe(node);
    if (this.#state) for (const child of node.children) sizes.observe(child);
    node.addEventListener("scroll", this.#moved, { passive: true });
    return () => {
      sizes.disconnect();
      node.removeEventListener("scroll", this.#moved);
      this.#node = null;
    };
  };

  #moved = () => {
    if (!this.#node || Math.abs(this.#node.scrollTop - this.#seen) <= SEEN_SLACK) return;
    this.#seen = this.#node.scrollTop;
    this.#byHand = true;
    this.#held = null;
    this.#track();
  };

  #track() {
    if (this.#state) this.#state.follow = this.atEnd;
    this.#anchor();
  }

  #anchor() {
    if (this.#node) this.#node.style.overflowAnchor = this.#held || this.#state?.follow ? "none" : "";
  }

  #centerOf(row: Element | null): number | null {
    if (!this.#node || !row) return null;
    const view = this.#node.getBoundingClientRect();
    const { top, bottom } = row.getBoundingClientRect();
    if (top >= view.top - SEEN_SLACK && bottom <= view.bottom + SEEN_SLACK) return null;
    return this.#node.scrollTop + (top + bottom - view.top - view.bottom) / 2;
  }

  #place(top: number | null) {
    if (!this.#node || top === null) return;
    this.#node.scrollTop = top;
    this.#seen = this.#node.scrollTop;
    this.#byHand = false;
    this.#track();
  }

  #settle() {
    const node = this.#node;
    if (!node) return;
    const before = this.#height;
    this.#height = node.clientHeight;
    const cut = this.#height < before && node.scrollHeight > before && node.scrollTop + before >= node.scrollHeight - END_SLACK;
    if (this.#held) this.#place(this.#held());
    else if (cut || this.#state?.follow) this.moveToEnd();
  }
}
