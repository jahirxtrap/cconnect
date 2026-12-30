import { isEditing } from "$lib/data/paneFocus.svelte";
import { watchAndroidInsets, type NativeInsets } from "./androidInsets";
import { can } from "./appWindow";
import { isTouch } from "./index";

export const COMPACT_WIDTH = 600;
export const MENU_GAP = 8;

class Layout {
  width = $state(window.innerWidth);
  height = $state(window.innerHeight);
  bottomInset = $state(0);
  leftInset = $state(0);
  rightInset = $state(0);
  insetsAnimated = $state(true);
  transfersInset = $state(0);
  docks = $state<Record<string, number>>({});
  keyboard = $state(0);
  safeTop = $state(0);
  safeBottom = $state(0);
  safeLeft = $state(0);
  safeRight = $state(0);

  #held: { width: number; height: number } | null = null;
  #native = false;

  readonly mobile = $derived(
    can.layout === "adaptive" ? this.height > this.width || this.width < COMPACT_WIDTH : can.layout === "mobile",
  );
  readonly dockInset = $derived(Math.max(0, ...Object.values(this.docks)));
  readonly touch = isTouch;

  readonly menuPadding = $derived({
    top: this.safeTop + MENU_GAP,
    bottom: this.safeBottom + this.keyboard + MENU_GAP,
    left: this.safeLeft + MENU_GAP,
    right: this.safeRight + MENU_GAP,
  });

  start() {
    this.#native = watchAndroidInsets((insets) => this.#applyInsets(insets));

    $effect(() => {
      document.documentElement.dataset.layout = this.mobile ? "mobile" : "wide";
    });

    $effect(() => {
      const measure = () => this.#measure();
      measure();
      window.addEventListener("resize", measure);
      return () => window.removeEventListener("resize", measure);
    });

    $effect(() => {
      const viewport = window.visualViewport;
      if (this.#native || !viewport) return;
      const track = () => {
        if (window.scrollY !== 0) window.scrollTo(0, 0);
        this.#applyKeyboard(Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop));
      };
      track();
      viewport.addEventListener("resize", track);
      viewport.addEventListener("scroll", track);
      return () => {
        viewport.removeEventListener("resize", track);
        viewport.removeEventListener("scroll", track);
      };
    });
  }

  #measure() {
    if (this.#held) return;
    this.width = window.innerWidth;
    this.height = window.innerHeight;
    this.#measureSafeArea();
  }

  get held(): boolean {
    return this.#held !== null;
  }

  get restored(): boolean {
    if (!this.#held) return true;
    return window.innerWidth === this.#held.width && (isTouch || window.innerHeight === this.#held.height);
  }

  hold() {
    if (this.#held) return;
    const { width, height } = document.body.getBoundingClientRect();
    this.#held = { width: window.innerWidth, height: window.innerHeight };
    document.body.style.width = `${width}px`;
    document.body.style.height = `${height}px`;
  }

  release() {
    if (!this.#held) return;
    this.#held = null;
    document.body.style.width = "";
    document.body.style.height = "";
    this.#measure();
  }

  #applyInsets({ top, bottom, left, right, keyboard, focused }: NativeInsets) {
    if (this.#leftWithKeyboard(keyboard, !focused)) return;
    this.#applyKeyboard(keyboard);
    const root = document.documentElement.style;
    for (const [side, inset] of Object.entries({ top, bottom, left, right })) {
      if (root.getPropertyValue(`--safe-${side}`) !== `${inset}px`) root.setProperty(`--safe-${side}`, `${inset}px`);
    }
    this.safeTop = top;
    this.safeBottom = bottom;
    this.safeLeft = left;
    this.safeRight = right;
  }

  #leftWithKeyboard(height: number, away = false) {
    return (away || document.visibilityState !== "visible") && Math.round(height) < this.keyboard && isEditing();
  }

  #applyKeyboard(height: number) {
    const next = Math.round(height);
    if (next === this.keyboard || this.#leftWithKeyboard(next)) return;
    const dismissed = next === 0 && this.keyboard > 0 && document.visibilityState === "visible";
    this.keyboard = next;
    document.documentElement.style.setProperty("--keyboard", `${next}px`);
    if (dismissed && isTouch && document.activeElement instanceof HTMLElement) document.activeElement.blur();
  }

  reserveTop(height: number) {
    const root = document.documentElement.style;
    if (height) root.setProperty("--safe-top", `${height}px`);
    else root.removeProperty("--safe-top");
    this.#measureSafeArea();
  }

  #measureSafeArea() {
    if (this.#native) return;
    const probe = document.createElement("div");
    probe.style.cssText =
      "position:fixed;top:0;left:0;visibility:hidden;pointer-events:none;" +
      "padding-top:var(--safe-top);padding-bottom:var(--safe-bottom);" +
      "padding-left:var(--safe-left);padding-right:var(--safe-right)";
    document.body.appendChild(probe);
    const style = getComputedStyle(probe);
    this.safeTop = parseFloat(style.paddingTop) || 0;
    this.safeBottom = parseFloat(style.paddingBottom) || 0;
    this.safeLeft = parseFloat(style.paddingLeft) || 0;
    this.safeRight = parseFloat(style.paddingRight) || 0;
    probe.remove();
  }
}

export const layout = new Layout();
