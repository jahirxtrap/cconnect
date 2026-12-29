import { trackDrag, type Press } from "./pointerGestures";
import { TOUCH_SLOP } from "./press";

export interface Span {
  top: number;
  bottom: number;
}

export interface Landing {
  at: number;
  y: number;
}

const EDGE = 48;
const EDGE_SPEED = 0.75;
const HALF = 2;

export abstract class ListDrag<S extends Span, L extends Landing> {
  dragged = $state<string | null>(null);
  offset = $state(0);

  protected spans: S[] = [];
  protected from = $state(-1);
  protected to = $state(-1);
  protected height = $state(0);
  protected pointer = 0;

  #tick = $state(0);
  #startY = 0;
  #grab = 0;
  #list: HTMLElement | null = null;
  #frame: number | null = null;
  #release: (() => void) | null = null;

  protected abstract measure(list: HTMLElement): S[];

  protected abstract keyOf(span: S): string | null;

  protected abstract landings(): L[];

  protected abstract land(landing: L): void;

  protected abstract settle(id: string): (() => void) | null;

  protected started() {}

  protected leaves(_event: PointerEvent): boolean {
    return false;
  }

  protected cleared() {}

  get active(): boolean {
    return this.dragged !== null;
  }

  protected shiftOf(key: string | null): number {
    void this.#tick;
    if (!this.active || key === null || this.to < 0) return 0;
    const at = this.spans.findIndex((span) => this.keyOf(span) === key);
    if (at < 0 || at === this.from) return 0;
    if (at > this.from && at < this.to) return -this.height;
    if (at >= this.to && at < this.from) return this.height;
    return 0;
  }

  protected press(event: PointerEvent, id: string, list: HTMLElement | null) {
    if (event.button === 0) this.#track(event, id, list, false);
  }

  protected take(id: string, x: number, y: number, touch: boolean, list: HTMLElement | null) {
    this.#track({ pointerId: null, clientX: x, clientY: y, pointerType: touch ? "touch" : "mouse" }, id, list, true);
  }

  #track(press: Press, id: string, list: HTMLElement | null, taken: boolean) {
    this.#release?.();
    this.#list = list;
    this.#startY = press.clientY;
    this.#release = trackDrag(
      press,
      {
        start: (at) => this.#start(id, at.clientY, taken),
        move: (event) => this.#move(event),
        end: (dropped) => this.#end(id, dropped),
      },
      { axis: "y", taken },
    );
  }

  #start(id: string, y: number, centered: boolean) {
    this.pointer = y;
    this.dragged = id;
    this.#measure();
    const span = this.spans[this.from];
    const size = span ? span.bottom - span.top : 0;
    this.height = size + this.#gap();
    this.#grab = span ? (centered ? size / HALF : y - span.top) : 0;
    this.to = this.from;
    this.started();
    this.#watch();
  }

  #gap(): number {
    const [before, span, after] = [this.from - 1, this.from, this.from + 1].map((at) => this.spans[at]);
    if (!span) return 0;
    const gaps = [before && span.top - before.bottom, after && after.top - span.bottom].filter((gap) => gap !== undefined);
    return gaps.length ? Math.max(0, Math.min(...gaps)) : 0;
  }

  #measure() {
    if (!this.#list) return;
    this.spans = this.measure(this.#list);
    this.from = this.spans.findIndex((span) => this.keyOf(span) === this.dragged);
    this.#tick++;
  }

  #watch() {
    let before = performance.now();
    const tick = (now: number) => {
      if (!this.active) {
        this.#frame = null;
        return;
      }
      this.#autoScroll(now - before);
      before = now;
      this.#measure();
      this.#follow();
      this.#aim();
      this.#frame = requestAnimationFrame(tick);
    };
    this.#frame = requestAnimationFrame(tick);
  }

  #move(event: PointerEvent) {
    this.pointer = event.clientY;
    event.preventDefault();
    if (this.leaves(event)) {
      this.#clear();
      return;
    }
    this.#follow();
    this.#aim();
  }

  #follow() {
    const span = this.spans[this.from];
    const first = this.spans[0];
    const last = this.spans[this.spans.length - 1];
    if (!span || !first || !last) {
      this.offset = this.pointer - this.#startY;
      return;
    }
    const wanted = this.pointer - this.#grab - span.top;
    this.offset = Math.max(first.top - span.top, Math.min(wanted, last.bottom - span.bottom));
  }

  #aim() {
    const span = this.spans[this.from];
    const top = span ? span.top + this.offset : this.pointer;
    let landing: L | null = null;
    let nearest = Number.POSITIVE_INFINITY;
    for (const candidate of this.landings()) {
      const y = candidate.at > this.from ? candidate.y - this.height : candidate.y;
      const distance = Math.abs(y - top);
      if (distance < nearest) {
        nearest = distance;
        landing = candidate;
      }
    }
    if (!landing) return;
    this.to = landing.at;
    this.land(landing);
  }

  #autoScroll(elapsed: number) {
    const list = this.#list;
    if (!list || Math.abs(this.pointer - this.#startY) <= TOUCH_SLOP) return;
    const box = list.getBoundingClientRect();
    if (this.pointer - box.top < EDGE) list.scrollTop -= EDGE_SPEED * elapsed;
    else if (box.bottom - this.pointer < EDGE) list.scrollTop += EDGE_SPEED * elapsed;
  }

  #end(id: string, dropped: boolean) {
    const commit = dropped ? this.settle(id) : null;
    this.#clear();
    commit?.();
  }

  #clear() {
    if (this.#frame !== null) cancelAnimationFrame(this.#frame);
    this.#frame = null;
    this.dragged = null;
    this.offset = 0;
    this.spans = [];
    this.height = 0;
    this.from = -1;
    this.to = -1;
    this.cleared();
    this.#release?.();
    this.#release = null;
  }
}
