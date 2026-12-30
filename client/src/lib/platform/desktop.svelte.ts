import { settings } from "$lib/data/settings.svelte";
import { t } from "$lib/i18n/index.svelte";
import type { DeviceBounds } from "$lib/screens/browser/deviceBrowser.svelte";
import { localServer } from "$lib/services/localServer.svelte";
import { can } from "./appWindow";
import { companion } from "./companion.svelte";
import { isDesktop, isTauri, systemName } from "./index";
import { layout } from "./layout.svelte";
import TRAY_TEMPLATE from "./trayTemplate.png?url";
import { revealWindow } from "./windowReveal";

const TRAY_ID = "cconnect";
const TEMPLATE_TRAY = systemName() === "macos";
const MAXIMIZE_HOVER_EVENT = "window-maximize-hover";

class Desktop {
  refreshTick = $state(0);
  maximized = $state(false);
  fullscreen = $state(false);
  maximizeHover = $state(false);
  alwaysOnTop = $state(can.pinned);
  name = $state<string | null>(null);

  readonly ownTitleBar = isDesktop && systemName() !== "macos";
  readonly titleBar = $derived(this.ownTitleBar && !this.fullscreen);
  readonly statusBar = $derived(this.ownTitleBar && !layout.mobile);
  readonly fullBar = $derived(this.statusBar && can.routes);
  readonly nativeCaption = isDesktop && systemName() === "windows";

  #trayActive = false;

  async #current() {
    const { getCurrentWindow } = await import("@tauri-apps/api/window");
    return getCurrentWindow();
  }

  async minimize() {
    await (await this.#current()).minimize();
  }

  async toggleMaximize() {
    await (await this.#current()).toggleMaximize();
  }

  async close() {
    await (await this.#current()).close();
  }

  async drag(double: boolean) {
    const current = await this.#current();
    if (double) await current.toggleMaximize();
    else await current.startDragging();
  }

  async toggleAlwaysOnTop() {
    const next = !this.alwaysOnTop;
    await (await this.#current()).setAlwaysOnTop(next);
    this.alwaysOnTop = next;
    if (can.pinned) await companion.pin(next);
  }

  async systemMenu() {
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("window_menu");
  }

  async placeMaximize(area: DeviceBounds | null) {
    if (!area) this.maximizeHover = false;
    const { invoke } = await import("@tauri-apps/api/core");
    await invoke("window_maximize_area", { area });
  }

  async toggleFullscreen() {
    if (!isTauri) {
      const root = document.documentElement;
      if (document.fullscreenElement) await document.exitFullscreen();
      else await root.requestFullscreen();
      return;
    }
    await this.setFullscreen(!(await (await this.#current()).isFullscreen()));
  }

  async setFullscreen(fullscreen: boolean) {
    await (await this.#current()).setFullscreen(fullscreen);
  }

  async monitorArea(): Promise<DeviceBounds | null> {
    const { currentMonitor } = await import("@tauri-apps/api/window");
    const [monitor, origin] = await Promise.all([currentMonitor(), (await this.#current()).innerPosition()]);
    if (!monitor) return null;
    const ratio = window.devicePixelRatio;
    return {
      x: (monitor.position.x - origin.x) / ratio,
      y: (monitor.position.y - origin.y) / ratio,
      width: monitor.size.width / ratio,
      height: monitor.size.height / ratio,
    };
  }

  async measure() {
    if (!isDesktop || layout.held) return;
    const current = await this.#current();
    const [maximized, fullscreen] = await Promise.all([current.isMaximized(), current.isFullscreen()]);
    if (layout.held) return;
    this.maximized = maximized;
    this.fullscreen = fullscreen;
  }

  async start() {
    if (!isTauri) return;
    this.name = await (await this.#current()).title();
    await this.#window();
    if (!can.services) return;
    void companion.watch();
    if (!isDesktop) return;
    await this.#tray();
    await localServer.watch();
    if (settings.localServerEnabled && (localServer.native || settings.localServerDir)) localServer.start();
  }

  async #window() {
    const { getCurrentWindow } = await import("@tauri-apps/api/window");
    const current = getCurrentWindow();

    if (isDesktop) {
      await this.measure();
      void current.onResized(() => this.measure());
      this.alwaysOnTop = await current.isAlwaysOnTop();
      if (can.pinned) await companion.pin(this.alwaysOnTop);
    }

    if (this.nativeCaption) {
      const { listen } = await import("@tauri-apps/api/event");
      void listen<boolean>(MAXIMIZE_HOVER_EVENT, (event) => (this.maximizeHover = event.payload));
    }

    void current.onCloseRequested(async (event) => {
      if (!settings.minimizeToTray || !this.#trayActive) return;
      event.preventDefault();
      await current.hide();
    });
  }

  async #tray() {
    const [{ TrayIcon }, { Menu }, { defaultWindowIcon }, { getCurrentWindow }] = await Promise.all([
      import("@tauri-apps/api/tray"),
      import("@tauri-apps/api/menu"),
      import("@tauri-apps/api/app"),
      import("@tauri-apps/api/window"),
    ]);

    const current = getCurrentWindow();
    const show = () => revealWindow(current);

    const menu = await Menu.new({
      items: [
        { id: "open", text: t("OPEN"), action: () => void show() },
        { id: "companion", text: t("COMPANION"), action: () => void companion.toggle() },
        { id: "exit", text: t("TRAY_EXIT"), action: () => void current.destroy() },
      ],
    });

    await TrayIcon.removeById(TRAY_ID).catch(() => undefined);

    try {
      await TrayIcon.new({
        id: TRAY_ID,
        icon: TEMPLATE_TRAY
          ? new Uint8Array(await (await fetch(TRAY_TEMPLATE)).arrayBuffer())
          : ((await defaultWindowIcon()) ?? undefined),
        iconIsTemplate: TEMPLATE_TRAY,
        tooltip: this.name ?? t("APP_NAME"),
        menu,
        showMenuOnLeftClick: false,
        action: (event) => {
          if (event.type === "Click" && event.button === "Left" && event.buttonState === "Up") void show();
        },
      });
      this.#trayActive = true;
    } catch {
      await current.show();
    }
  }
}

export const desktop = new Desktop();
