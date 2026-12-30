import { isTauri, isTouch } from "./index";
import { layout } from "./layout.svelte";

interface NativeVideo extends HTMLVideoElement {
  webkitEnterFullscreen?: () => void;
}

const TURN_LIMIT_MS = 1000;

const isUpright = (video: HTMLVideoElement | null): boolean => video !== null && video.videoHeight > video.videoWidth;

const turnedBack = () =>
  new Promise<void>((resolve) => {
    const check = () => {
      if (window.innerWidth < window.innerHeight) done();
    };
    const done = () => {
      clearTimeout(limit);
      window.removeEventListener("resize", check);
      resolve();
    };
    const limit = setTimeout(done, TURN_LIMIT_MS);
    window.addEventListener("resize", check);
    check();
  });

class Fullscreen {
  element = $state<Element | null>(null);
  #turned = false;

  readonly portalTarget = $derived<HTMLElement | string>(
    this.element instanceof HTMLElement && this.element !== document.documentElement ? this.element : "body",
  );

  constructor() {
    if (typeof document === "undefined") return;
    this.element = document.fullscreenElement;
    document.addEventListener("fullscreenchange", () => {
      this.element = document.fullscreenElement;
      if (!this.element) return void this.#settle();
      if (isTouch) layout.hold();
      this.#tell();
    });
    window.addEventListener("resize", () => this.element && this.#tell());
  }

  #tell() {
    window.AndroidFullscreen?.settled(this.element !== null, window.innerWidth > window.innerHeight);
  }

  async #settle() {
    if (window.AndroidFullscreen?.turned() ?? this.#turned) {
      this.#turned = false;
      const back = turnedBack();
      if (!isTauri) screen.orientation.unlock?.();
      await back;
    }
    if (document.fullscreenElement) return;
    layout.release();
    this.#tell();
  }

  #turn(upright: boolean) {
    if (isTauri || !isTouch || upright) return;
    void screen.orientation.lock?.("landscape").then(
      () => (this.#turned = true),
      () => {},
    );
  }

  supported(video: HTMLVideoElement | null = null): boolean {
    return document.fullscreenEnabled || typeof (video as NativeVideo | null)?.webkitEnterFullscreen === "function";
  }

  holds(target: Element | null): boolean {
    return target !== null && this.element === target;
  }

  async leave() {
    if (document.fullscreenElement) await document.exitFullscreen();
  }

  async toggle(target: HTMLElement, video: HTMLVideoElement | null = null) {
    if (this.holds(target)) return this.leave();
    if (document.fullscreenEnabled) {
      const upright = isUpright(video);
      window.AndroidFullscreen?.shape(upright);
      if (isTouch) layout.hold();
      try {
        await target.requestFullscreen();
      } catch (refused) {
        layout.release();
        throw refused;
      }
      this.#turn(upright);
      return;
    }
    (video as NativeVideo | null)?.webkitEnterFullscreen?.();
  }
}

export const fullscreen = new Fullscreen();
