import PictureInPicture from "@lucide/svelte/icons/picture-in-picture";
import PictureInPicture2 from "@lucide/svelte/icons/picture-in-picture-2";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { t } from "$lib/i18n/index.svelte";
import type { IconSource } from "$lib/ui/icons";
import { can, COMPANION_WINDOW } from "./appWindow";
import { isDesktop, isTauri } from "./index";
import { store } from "./storage";
import { onWake } from "./wake";
import { revealWindow } from "./windowReveal";

const MAIN_WINDOW = "main";

export const COMPANION_ICON: IconSource = PictureInPicture2;

export const COMPANION_RETURN_ICON: IconSource = PictureInPicture;

const SHOWN_EVENT = "companion-shown";
const OPEN_KEY = "companion.open";
const SIZE = { width: 400, height: 480 };
const FRAME_STYLE = "position:fixed;inset:0;width:100%;height:100%;border:0";

interface BubbleBridge {
  available(): boolean;
  shown(): boolean;
  toggle(): boolean;
  restore(): boolean;
  openApp(): void;
}

const bubble = (window as unknown as { AndroidBubble?: BubbleBridge }).AndroidBubble ?? null;

const picture = !isTauri && "documentPictureInPicture" in window ? documentPictureInPicture : null;

class Companion {
  shown = $state(false);

  readonly supported = can.services && (isDesktop || !!bubble?.available() || !!picture);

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
    this.shown = (await WebviewWindow.getByLabel(COMPANION_WINDOW)) !== null;
    if (open && !this.shown) await this.#toggle(false);
  }

  async toggle() {
    if (picture) await this.#picture(picture);
    else if (bubble) this.#set(bubble.toggle());
    else await this.#toggle(true);
  }

  async openMain() {
    if (bubble) {
      bubble.openApp();
      return;
    }
    const { WebviewWindow } = await import("@tauri-apps/api/webviewWindow");
    const main = await WebviewWindow.getByLabel(MAIN_WINDOW);
    if (main) await revealWindow(main);
    await getCurrentWindow().close();
  }

  async #toggle(focus: boolean) {
    const { invoke } = await import("@tauri-apps/api/core");
    this.#set(await invoke<boolean>("companion_toggle", { title: t("COMPANION"), focus, ...SIZE }));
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
