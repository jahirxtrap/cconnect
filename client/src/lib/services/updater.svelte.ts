import { Channel, invoke } from "@tauri-apps/api/core";
import { t } from "$lib/i18n/index.svelte";
import { isMobile, isTauri, openExternal } from "$lib/platform";
import { trackAndroidInstall } from "$lib/platform/androidInstaller";
import type { Release } from "./githubApi";

interface Progress {
  received: number;
  total: number;
}

type Fetched = "ready" | "cancelled" | "missing";

class Updater {
  progress = $state<number | null>(null);
  ready = $state<string | null>(null);
  cancelled = $state(false);

  cancel() {
    this.cancelled = true;
    if (isMobile) window.AndroidInstaller?.cancel();
    else void invoke("update_cancel");
  }

  async find(version: string) {
    if (!isTauri) return;
    const found = isMobile
      ? (window.AndroidInstaller?.ready(version) ?? false)
      : await invoke<boolean>("update_ready", { version }).catch(() => false);
    this.ready = found ? version : null;
  }

  async reload() {
    if ("caches" in window) {
      const keys = await caches.keys().catch(() => [] as string[]);
      await Promise.all(keys.map((key) => caches.delete(key)));
    }
    location.reload();
  }

  async update(release: Release): Promise<boolean> {
    if (!isTauri) return false;
    this.cancelled = false;
    this.progress = 0;
    try {
      return await (isMobile ? this.#android(release) : this.#desktop(release));
    } catch {
      return false;
    } finally {
      this.progress = null;
    }
  }

  async #desktop(release: Release): Promise<boolean> {
    if (this.ready !== release.tag) {
      const progress = new Channel<Progress>();
      progress.onmessage = ({ received, total }) => {
        if (total > 0) this.progress = received / total;
      };
      const fetched = await invoke<Fetched>("update_download", { onProgress: progress });
      if (fetched !== "ready") return false;
      this.ready = release.tag;
    }
    try {
      await invoke("update_install");
      return true;
    } catch {
      await this.find(release.tag);
      return false;
    }
  }

  async #android(release: Release): Promise<boolean> {
    const bridge = window.AndroidInstaller;
    if (!release.apkUrl) return false;
    if (!bridge) {
      openExternal(release.apkUrl);
      return true;
    }
    const outcome = await trackAndroidInstall(
      bridge,
      release.apkUrl,
      release.tag,
      t("APP_UPDATED_TAP"),
      t("UPDATES"),
      (value) => (this.progress = value),
    );
    this.ready = outcome === "ready" ? release.tag : null;
    return outcome !== "failed";
  }
}

export const updater = new Updater();
