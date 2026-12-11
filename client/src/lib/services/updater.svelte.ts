import { t } from "$lib/i18n/index.svelte";
import { isMobile, isTauri, openExternal } from "$lib/platform";
import { androidInstaller, trackAndroidInstall } from "$lib/platform/androidInstaller";

class Updater {
  progress = $state<number | null>(null);
  cancelled = $state(false);

  get cancellable(): boolean {
    return isMobile;
  }

  cancel() {
    this.cancelled = true;
    androidInstaller()?.cancel();
  }

  async reload() {
    if ("caches" in window) {
      const keys = await caches.keys().catch(() => [] as string[]);
      await Promise.all(keys.map((key) => caches.delete(key)));
    }
    location.reload();
  }

  async update(apkUrl: string | null): Promise<boolean> {
    if (!isTauri) return false;
    this.cancelled = false;
    this.progress = 0;
    try {
      return await (isMobile ? this.#android(apkUrl) : this.#desktop());
    } catch {
      return false;
    } finally {
      this.progress = null;
    }
  }

  async #desktop(): Promise<boolean> {
    const [{ check }, { relaunch }] = await Promise.all([
      import("@tauri-apps/plugin-updater"),
      import("@tauri-apps/plugin-process"),
    ]);
    const update = await check();
    if (!update) return false;
    let total = 0;
    let received = 0;
    await update.download((event) => {
      if (event.event === "Started") total = event.data.contentLength ?? 0;
      else if (event.event === "Progress" && total > 0) {
        received += event.data.chunkLength;
        this.progress = received / total;
      }
    });
    await update.install();
    await relaunch();
    return true;
  }

  async #android(apkUrl: string | null): Promise<boolean> {
    const bridge = androidInstaller();
    if (!apkUrl) return false;
    if (!bridge) {
      openExternal(apkUrl);
      return true;
    }
    const installed = await trackAndroidInstall(bridge, apkUrl, t("APP_UPDATED_TAP"), (value) => (this.progress = value));
    if (installed === null) this.cancelled = true;
    return !!installed;
  }
}

export const updater = new Updater();
