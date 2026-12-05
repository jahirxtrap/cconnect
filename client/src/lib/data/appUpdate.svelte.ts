import { serverStatus } from "./serverStatus.svelte";
import { t } from "$lib/i18n/index.svelte";
import { isTauri, openExternal } from "$lib/platform";
import type { Release } from "$lib/services/githubApi";
import { updater } from "$lib/services/updater.svelte";
import { Peek } from "$lib/ui/peek.svelte";

class AppUpdate {
  readonly peek = new Peek();
  readonly release = $derived(serverStatus.release);
  readonly available = $derived(serverStatus.updateAvailable && !!serverStatus.release);
  readonly downloading = $derived(updater.progress !== null);
  readonly offered = $derived(this.available || this.downloading || !!updater.pending);

  readonly label = $derived(
    this.downloading
      ? t("CANCEL")
      : updater.pending
        ? t("INSTALL")
        : this.available
          ? t("UPDATE_ACTION")
          : serverStatus.releaseChecking
            ? t("CHECKING_UPDATES")
            : t("CHECK_UPDATES"),
  );

  check() {
    return serverStatus.checkRelease(true);
  }

  async #start(target: Release) {
    if (!isTauri) {
      await updater.reload();
      return;
    }
    let ready = target;
    if (!ready.installerUrl) {
      await this.check();
      ready = serverStatus.release ?? ready;
    }
    if (!ready.installerUrl) {
      openExternal(ready.url);
      return;
    }
    const version = ready.tag.replace(/^v/, "");
    if (await updater.download(ready.installerUrl, version)) this.peek.show();
    else if (!updater.cancelled) openExternal(ready.url);
  }

  act() {
    if (this.downloading) updater.cancel();
    else if (updater.pending) void updater.install();
    else if (this.available && this.release) void this.#start(this.release);
    else void this.check();
  }
}

export const appUpdate = new AppUpdate();
