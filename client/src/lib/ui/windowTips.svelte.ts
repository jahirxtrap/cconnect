import { mount } from "svelte";
import { TOUCH_TIP_MS } from "./motion";
import { visibleBox } from "./visibleBox";
import WindowTip from "./WindowTip.svelte";

export interface TipAnchor {
  x: number;
  top: number;
  bottom: number;
}

export interface PointerTip {
  node: HTMLElement;
  label: () => string;
  hint: () => string;
}

export interface PressTip {
  node: HTMLElement;
  anchor: TipAnchor;
  text: string;
  within: HTMLElement | null;
}

const HALF = 2;

export const tipAnchorOf = (node: HTMLElement): TipAnchor => {
  const box = visibleBox(node);
  return { x: box.left + box.width / HALF, top: box.top, bottom: box.bottom };
};

export class WindowTips {
  pointer = $state.raw<PointerTip | null>(null);
  press = $state.raw<PressTip | null>(null);
  #mounted = false;
  #timer: ReturnType<typeof setTimeout> | null = null;

  #ready() {
    if (this.#mounted) return;
    this.#mounted = true;
    mount(WindowTip, { target: document.body, props: { tips: this } });
  }

  #stopTimer() {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = null;
  }

  point(node: HTMLElement, label: () => string, hint: () => string) {
    this.#ready();
    if (this.pointer?.node !== node) this.pointer = { node, label, hint };
  }

  unpoint(node: HTMLElement | null = null) {
    if (node === null || this.pointer?.node === node) this.pointer = null;
  }

  pin(node: HTMLElement, text: string, touch: boolean) {
    this.#ready();
    this.#stopTimer();
    this.press = { node, anchor: tipAnchorOf(node), text, within: touch ? node : null };
    if (touch) this.#timer = setTimeout(() => this.unpin(), TOUCH_TIP_MS);
  }

  pinAt(node: HTMLElement, x: number, text: string) {
    this.#ready();
    this.#stopTimer();
    this.press = { node, anchor: { ...tipAnchorOf(node), x }, text, within: node };
  }

  unpin(node: HTMLElement | null = null) {
    if (node !== null && this.press?.node !== node) return;
    this.#stopTimer();
    this.press = null;
  }
}

export const windowTips = new WindowTips();
