import { painted } from "./afterPaint";
import { desktop } from "./desktop.svelte";
import { isTauri, isTouch } from "./index";
import { layout } from "./layout.svelte";

interface NativeVideo extends HTMLVideoElement {
  webkitEnterFullscreen?: () => void;
}

const RESIZE_LIMIT_MS = 1000;
const COVER = "data-fullscreen-cover";

const windowResized = (reached: () => boolean) =>
  new Promise<void>((resolve) => {
    const check = () => {
      if (reached()) done();
    };
    const done = () => {
      clearTimeout(limit);
      window.removeEventListener("resize", check);
      resolve();
    };
    const limit = setTimeout(done, RESIZE_LIMIT_MS);
    window.addEventListener("resize", check);
    check();
  });

const canCover = (frame: Element | null): frame is HTMLElement =>
  frame instanceof HTMLElement && frame.isConnected && "popover" in frame;

const cover = (frame: HTMLElement): (() => void) => {
  frame.popover = "manual";
  frame.setAttribute(COVER, "");
  frame.showPopover();
  return () => {
    frame.removeAttribute(COVER);
    frame.popover = null;
  };
};

class Fullscreen {
  element = $state<Element | null>(null);
  stage = $state<string | null>(null);

  #uncover: (() => void) | null = null;

  readonly portalTarget = $derived<HTMLElement | string>(
    this.element instanceof HTMLElement && this.element !== document.documentElement ? this.element : "body",
  );

  constructor() {
    if (typeof document === "undefined") return;
    this.element = document.fullscreenElement;
    document.addEventListener("fullscreenchange", () => {
      if (!document.fullscreenElement) return void this.#settle();
      this.element = document.fullscreenElement;
      if (this.element !== document.documentElement) layout.hold();
      this.#tell();
    });
    window.addEventListener("resize", () => this.#tell());
    window.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || event.defaultPrevented || !this.#covering) return;
      event.preventDefault();
      void this.leave();
    });
  }

  get #covering(): boolean {
    return this.#uncover !== null;
  }

  #tell() {
    window.AndroidFullscreen?.settled(document.fullscreenElement !== null, window.innerWidth > window.innerHeight);
  }

  async #fill(full: boolean) {
    if (window.AndroidFullscreen) return window.AndroidFullscreen.immerse(full);
    if (desktop.fullscreen) return;
    await desktop.setFullscreen(full);
    await windowResized(() => layout.restored !== full);
  }

  async #grow(target: HTMLElement) {
    const area = desktop.ownTitleBar ? await desktop.monitorArea() : null;
    if (this.element) return;
    layout.hold();
    this.element = target;
    this.stage =
      area && `inset: auto; left: ${area.x}px; top: ${area.y}px; width: ${area.width}px; height: ${area.height}px`;
    this.#uncover = cover(target);
    await painted();
    if (this.#covering) await this.#fill(true);
    this.stage = null;
  }

  async #shrink(uncover: () => void) {
    this.#uncover = null;
    await this.#fill(false);
    uncover();
    this.stage = null;
    this.#release();
  }

  async #settle() {
    if (!window.AndroidFullscreen) {
      const uncover = !layout.restored && canCover(this.element) ? cover(this.element) : null;
      await windowResized(() => layout.restored);
      uncover?.();
    } else if (window.AndroidFullscreen.turned()) {
      this.element = null;
      await windowResized(() => layout.restored);
    }
    if (document.fullscreenElement) return;
    this.#release();
    this.#tell();
  }

  #release() {
    this.element = null;
    layout.release();
    void desktop.measure();
  }

  #turn(upright: boolean) {
    if (isTauri || !isTouch || upright) return;
    void screen.orientation.lock?.("landscape").catch(() => {});
  }

  supported(video: HTMLVideoElement | null = null): boolean {
    return document.fullscreenEnabled || typeof (video as NativeVideo | null)?.webkitEnterFullscreen === "function";
  }

  holds(target: Element | null): boolean {
    return target !== null && this.element === target;
  }

  async leave() {
    if (this.#uncover) await this.#shrink(this.#uncover);
    else if (document.fullscreenElement) await document.exitFullscreen();
  }

  async toggle(target: HTMLElement, video: HTMLVideoElement, isUpright: () => Promise<boolean>) {
    if (this.holds(target)) return this.leave();
    const upright = isTouch && (await isUpright());
    const stays = desktop.ownTitleBar || window.AndroidFullscreen?.turns(upright) === false;
    if (stays && canCover(target)) return this.#grow(target);
    if (document.fullscreenEnabled) {
      layout.hold();
      try {
        await target.requestFullscreen();
      } catch (refused) {
        layout.release();
        throw refused;
      }
      this.#turn(upright);
      return;
    }
    (video as NativeVideo).webkitEnterFullscreen?.();
  }
}

export const fullscreen = new Fullscreen();
