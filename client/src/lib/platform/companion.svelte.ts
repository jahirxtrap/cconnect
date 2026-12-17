import PictureInPicture2 from "@lucide/svelte/icons/picture-in-picture-2";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { t } from "$lib/i18n/index.svelte";
import type { IconSource } from "$lib/ui/icons";
import PictureReturnIcon from "$lib/ui/PictureReturnIcon.svelte";
import { can, COMPANION_WINDOW } from "./appWindow";
import { isDesktop, isTauri } from "./index";
import { store } from "./storage";
import { onWake } from "./wake";
import { revealWindow } from "./windowReveal";

const MAIN_WINDOW = "main";

export const COMPANION_ICON: IconSource = PictureInPicture2;

export const COMPANION_RETURN_ICON: IconSource = PictureReturnIcon;

const SHOWN_EVENT = "companion-shown";
const NOTICE_EVENT = "companion-notice";
const EXPAND_EVENT = "companion-expand";
const COLLAPSE_EVENT = "companion-collapse";
const OPEN_EVENT = "companion-open";
const RETURN_EVENT = "companion-return";
const OPEN_KEY = "companion.open";
const DOCKED_KEY = "companion.docked";
const PINNED_KEY = "companion.pinned";
const FOCUSED_KEY = "companion.focused";
const SIZE_KEY = "companion.size";
const SIZE = { width: 400, height: 480 };
const NOTICE_SIZE = { width: 320, height: 96 };
const FRAME_STYLE = "position:fixed;inset:0;width:100%;height:100%;border:0";

export const BUBBLE_SIZE = 56;

interface Viewport {
  width: number;
  height: number;
}

export interface CompanionNotice {
  title: string;
  body: string | null;
  sessionId: string | null;
}

const painted = () => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));

interface BubbleBridge {
  available(): boolean;
  shown(): boolean;
  toggle(): boolean;
  restore(): boolean;
  openApp(tab: string): void;
  keep(kept: boolean): void;
  serving(): boolean;
}

interface ServeHost {
  __cconnectServe?: (serving: boolean) => void;
}

const bubble = (window as unknown as { AndroidBubble?: BubbleBridge }).AndroidBubble ?? null;

interface CompanionFrame {
  __cconnectCompanionOpen?: (sessionId: string) => void;
}

interface ReturnHost {
  __cconnectCompanionReturn?: (tabId: string) => void;
}

const picture = !isTauri && "documentPictureInPicture" in window ? documentPictureInPicture : null;

const leftDocked = () => store.get(DOCKED_KEY, false);

const openSize = () => store.get<Viewport>(SIZE_KEY, SIZE);

class Companion {
  shown = $state(false);
  docked = $state(can.collapse && leftDocked());
  collapsed = $state<Viewport | null>(this.docked ? openSize() : null);
  unread = $state.raw<CompanionNotice | null>(null);

  #reveal: ((sessionId: string) => void) | null = null;
  #places = true;

  readonly supported = can.services && (isDesktop || !!bubble?.available() || !!picture);
  readonly keepable = can.services && !!bubble?.available();
  serving = $state(!can.services && !!bubble?.serving());

  keepAlive(kept: boolean) {
    bubble?.keep(kept);
    void import("@tauri-apps/api/core").then(({ invoke }) => invoke("companion_keep", { kept }));
  }

  serve() {
    (window as unknown as ServeHost).__cconnectServe = (serving) => (this.serving = serving);
  }

  get focused(): boolean {
    return this.shown && store.get(FOCUSED_KEY, false);
  }

  #set(shown: boolean) {
    this.shown = shown;
    store.set(OPEN_KEY, shown);
  }

  async watch() {
    if (!this.supported) return;
    if (picture) {
      this.shown = !!(picture.window as Window | null);
      return;
    }
    const open = store.get(OPEN_KEY, false);
    if (bubble) {
      this.shown = open ? bubble.restore() : bubble.shown();
      onWake(() => (this.shown = bubble.shown()));
      (window as unknown as { __cconnectBubble?: (shown: boolean) => void }).__cconnectBubble = (shown) => this.#set(shown);
      return;
    }
    const [{ listen }, { WebviewWindow }] = await Promise.all([
      import("@tauri-apps/api/event"),
      import("@tauri-apps/api/webviewWindow"),
    ]);
    void listen<boolean>(SHOWN_EVENT, (event) => this.#set(event.payload));
    void this.#askPlaces();
    this.shown = (await WebviewWindow.getByLabel(COMPANION_WINDOW)) !== null;
    if (open && !this.shown) await this.#toggle(false);
  }

  async toggle() {
    if (picture) await this.#picture(picture);
    else if (bubble) this.#set(bubble.toggle());
    else if (this.shown && !this.#pinned) await this.#raise(COMPANION_WINDOW, EXPAND_EVENT);
    else await this.#toggle(true);
  }

  async pin(pinned: boolean) {
    store.set(PINNED_KEY, pinned);
    await getCurrentWindow().setSkipTaskbar(pinned);
  }

  async openMain(tabId: string | null) {
    if (bubble) {
      bubble.openApp(tabId ?? "");
      return;
    }
    await this.#raise(MAIN_WINDOW, RETURN_EVENT, tabId ?? undefined);
    await getCurrentWindow().close();
  }

  async returns(reveal: (tabId: string) => void) {
    (window as unknown as ReturnHost).__cconnectCompanionReturn = reveal;
    if (!isDesktop) return;
    const { listen } = await import("@tauri-apps/api/event");
    void listen<string | null>(RETURN_EVENT, (event) => event.payload && reveal(event.payload));
  }

  async collapse() {
    if (this.collapsed) return;
    store.set<Viewport>(SIZE_KEY, { width: window.innerWidth, height: window.innerHeight });
    this.collapsed = openSize();
    this.#reportFocus();
    await painted();
    await this.#shape(true);
    this.#dock(true);
  }

  async expand() {
    if (!this.docked) return;
    const unread = this.unread;
    this.unread = null;
    this.#dock(false);
    this.hideNotice();
    if (unread?.sessionId) this.#reveal?.(unread.sessionId);
    await painted();
    await this.#shape(false);
    this.collapsed = null;
    this.#reportFocus();
  }

  open(sessionId: string): boolean {
    if (!this.shown || bubble) return false;
    if (picture) {
      const frame = (picture.window as Window | null)?.document.querySelector("iframe")?.contentWindow as unknown as CompanionFrame | null;
      const open = frame?.__cconnectCompanionOpen;
      open?.(sessionId);
      return !!open;
    }
    void this.#raise(COMPANION_WINDOW, OPEN_EVENT, sessionId);
    return true;
  }

  async listen(reveal: (sessionId: string) => void) {
    this.#reveal = reveal;
    this.#reportFocus();
    for (const change of ["focus", "blur"]) window.addEventListener(change, () => this.#reportFocus());
    document.addEventListener("visibilitychange", () => this.#reportFocus());
    window.addEventListener("pagehide", () => store.set(FOCUSED_KEY, false));
    if (!can.collapse) {
      (window as unknown as CompanionFrame).__cconnectCompanionOpen = reveal;
      return;
    }
    const { listen } = await import("@tauri-apps/api/event");
    void listen<string>(OPEN_EVENT, (event) => void this.#open(event.payload));
    void listen<CompanionNotice>(NOTICE_EVENT, (event) => void this.#receive(event.payload));
    void listen(EXPAND_EVENT, () => void this.expand());
    void listen(COLLAPSE_EVENT, () => void this.collapse());
    void this.#askPlaces();
    await painted();
    if (this.docked) await this.#shape(true);
  }

  paint() {
    document.documentElement.classList.toggle("collapsed", !!this.collapsed);
  }

  takes(notice: CompanionNotice): boolean {
    if (!isDesktop || !this.shown || !leftDocked()) return false;
    void import("@tauri-apps/api/event").then(({ emitTo }) => emitTo(COMPANION_WINDOW, NOTICE_EVENT, notice));
    return this.#floats;
  }

  hideNotice() {
    void import("@tauri-apps/api/core").then(({ invoke }) => invoke("companion_notice_close", { expand: false }));
  }

  get #pinned() {
    return store.get(PINNED_KEY, true);
  }

  get #floats() {
    return this.#pinned && this.#places;
  }

  async #askPlaces() {
    const { invoke } = await import("@tauri-apps/api/core");
    this.#places = await invoke<boolean>("companion_places");
  }

  #reportFocus() {
    store.set(FOCUSED_KEY, document.visibilityState === "visible" && document.hasFocus() && !this.collapsed);
  }

  async #open(sessionId: string) {
    await this.expand();
    this.#reveal?.(sessionId);
  }

  async #raise(label: string, then?: string, payload?: string) {
    const [{ WebviewWindow }, { emitTo }] = await Promise.all([
      import("@tauri-apps/api/webviewWindow"),
      import("@tauri-apps/api/event"),
    ]);
    const target = await WebviewWindow.getByLabel(label);
    if (target) await revealWindow(target);
    if (then) await emitTo(label, then, payload);
  }

  #dock(docked: boolean) {
    this.docked = docked;
    store.set(DOCKED_KEY, docked);
  }

  async #receive(notice: CompanionNotice) {
    if (!this.docked) return;
    this.unread = notice;
    if (!this.#floats) return;
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("companion_notice", { title: notice.title, body: notice.body, ...NOTICE_SIZE });
  }

  async #shape(collapsed: boolean) {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("companion_collapse", { collapsed, diameter: BUBBLE_SIZE });
  }

  async #toggle(focus: boolean) {
    const { invoke } = await import("@tauri-apps/api/core");
    const docked = leftDocked();
    const shape = { ...openSize(), circle: docked ? BUBBLE_SIZE : null };
    this.#set(await invoke<boolean>("companion_toggle", { title: t("COMPANION"), focus: focus && !docked, ...shape }));
  }

  async #picture(host: DocumentPictureInPicture) {
    const open = host.window as Window | null;
    if (open) {
      open.close();
      return;
    }
    const floating = await host.requestWindow(SIZE);
    floating.document.title = t("COMPANION");
    const frame = floating.document.createElement("iframe");
    frame.name = COMPANION_WINDOW;
    frame.src = new URL(import.meta.env.BASE_URL, location.origin).href;
    frame.style.cssText = FRAME_STYLE;
    floating.document.body.append(frame);
    floating.addEventListener("pagehide", () => (this.shown = false));
    this.shown = true;
  }
}

export const companion = new Companion();
