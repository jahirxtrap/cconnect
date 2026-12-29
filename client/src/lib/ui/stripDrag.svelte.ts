import { flushSync } from "svelte";
import { trackDrag, type Press } from "./pointerGestures";
import { TOUCH_SLOP } from "./press";

const EDGE = 56;
const STEP = 12;
const HALF = 2;

export type StripCross = "stay" | "joined" | "left";

export interface StripOptions {
  group: string;
  strip: HTMLElement | null;
  onMove?: (id: string, index: number) => void;
  onSelect?: (id: string) => void;
  onDrop?: () => void;
  onCross?: (id: string, x: number, y: number) => StripCross;
}

const shared = $state({ id: "", group: "", dx: 0 });

export class StripDrag {
  #grabX = 0;
  #pointerX = 0;
  #chips = new Map<string, HTMLElement>();

  constructor(private readonly options: () => StripOptions) {}

  get held(): string {
    return shared.group === this.options().group ? shared.id : "";
  }

  get dx(): number {
    return shared.dx;
  }

  get dragging(): boolean {
    return shared.id !== "";
  }

  register = (id: string) => (element: HTMLElement) => {
    this.#chips.set(id, element);
    return () => this.#chips.delete(id);
  };

  widthOf = (id: string) => this.#chips.get(id)?.offsetWidth ?? 0;

  centerOf = (id: string) => {
    const element = this.#chips.get(id);
    return element ? element.offsetLeft + element.offsetWidth / HALF : 0;
  };

  shows(id: string): boolean {
    const strip = this.options().strip?.getBoundingClientRect();
    const chip = this.#chips.get(id)?.getBoundingClientRect();
    return !!strip && !!chip && chip.left >= strip.left && chip.right <= strip.right;
  }

  reveal(id: string) {
    const strip = this.options().strip;
    if (!strip || this.dragging) return;
    const viewport = strip.clientWidth;
    if (viewport <= 0) return;
    const target = this.centerOf(id) - viewport / HALF;
    strip.scrollTo({
      left: Math.min(Math.max(target, 0), Math.max(strip.scrollWidth - viewport, 0)),
      behavior: "smooth",
    });
  }

  onPointerDown(event: PointerEvent, id: string) {
    if (event.button !== 0) return;
    event.preventDefault();
    this.#track(id, event, false);
  }

  adopt(id: string, pointerId: number, x: number) {
    this.#track(id, { pointerId, clientX: x, clientY: 0, pointerType: "mouse" }, true);
  }

  #dragged() {
    return document.querySelector<HTMLElement>(
      `[data-strip="${this.options().group}"] [data-tab="${CSS.escape(shared.id)}"]`,
    );
  }

  #rowOf(chip: HTMLElement) {
    return [...(chip.parentElement?.querySelectorAll<HTMLElement>("[data-tab]") ?? [])];
  }

  #follow() {
    const chip = this.#dragged();
    if (!chip) return;
    shared.dx = this.#pointerX - this.#grabX - (chip.getBoundingClientRect().left - shared.dx);
  }

  #reorder() {
    const chip = this.#dragged();
    const onMove = this.options().onMove;
    if (!chip || !onMove) return;
    const row = this.#rowOf(chip);
    const from = row.indexOf(chip);
    const spacing = chip.parentElement ? Number.parseFloat(getComputedStyle(chip.parentElement).columnGap) || 0 : 0;
    if (shared.dx > 0 && from < row.length - 1) {
      const width = row[from + 1].offsetWidth;
      if (width > 0 && shared.dx > width / HALF + spacing) {
        onMove(shared.id, from + 1);
        shared.dx -= width + spacing;
      }
      return;
    }
    if (shared.dx < 0 && from > 0) {
      const width = row[from - 1].offsetWidth;
      if (width > 0 && shared.dx < -(width / HALF + spacing)) {
        onMove(shared.id, from - 1);
        shared.dx += width + spacing;
      }
    }
  }

  #insert() {
    const chip = this.#dragged();
    const onMove = this.options().onMove;
    if (!chip || !onMove) return;
    const row = this.#rowOf(chip).filter((node) => node !== chip);
    onMove(
      shared.id,
      row.filter((node) => node.getBoundingClientRect().left + node.offsetWidth / HALF < this.#pointerX).length,
    );
  }

  #maxScroll(scroller: HTMLElement) {
    const tail = scroller.lastElementChild as HTMLElement | null;
    return tail ? Math.max(0, tail.offsetLeft + tail.offsetWidth - scroller.clientWidth) : 0;
  }

  #autoScroll = () => {
    const chip = shared.id ? this.#dragged() : null;
    const scroller = chip?.parentElement;
    if (!chip || !scroller) return;
    const viewport = scroller.clientWidth;
    const limit = this.#maxScroll(scroller);
    const visible = chip.getBoundingClientRect().left + chip.offsetWidth / HALF - scroller.getBoundingClientRect().left;
    const direction =
      visible < EDGE && scroller.scrollLeft > 0 ? -1 : visible > viewport - EDGE && scroller.scrollLeft < limit ? 1 : 0;
    if (direction !== 0) {
      scroller.scrollLeft = Math.max(0, Math.min(scroller.scrollLeft + direction * STEP, limit));
      this.#follow();
      this.#reorder();
    }
    requestAnimationFrame(this.#autoScroll);
  };

  #start(id: string, x: number, centered: boolean) {
    const box = this.#chips.get(id)?.getBoundingClientRect();
    this.#grabX = box ? (centered ? box.width / HALF : x - box.left) : 0;
    this.#pointerX = x;
    shared.id = id;
    shared.group = this.options().group;
    shared.dx = 0;
    this.#autoScroll();
  }

  #end() {
    if (shared.id) this.options().onDrop?.();
    this.#reset();
  }

  #reset() {
    shared.id = "";
    shared.group = "";
    shared.dx = 0;
  }

  #track(id: string, press: Press, taken: boolean) {
    const release = trackDrag(
      press,
      {
        start: (at) => this.#start(id, at.clientX, taken),
        move: (event) => {
          this.#pointerX = event.clientX;
          const crossed = flushSync((): StripCross => this.options().onCross?.(id, event.clientX, event.clientY) ?? "stay");
          if (crossed === "left") {
            release();
            this.#reset();
            return;
          }
          if (crossed === "joined") flushSync(() => this.#insert());
          this.#follow();
          if (crossed === "stay") this.#reorder();
        },
        end: () => this.#end(),
        tap: () => this.options().onSelect?.(id),
        pan: (dx) => {
          const strip = this.options().strip;
          if (strip) strip.scrollLeft -= dx;
        },
      },
      { slop: TOUCH_SLOP, axis: "x", taken },
    );
  }
}
