import { serverStatus } from "./serverStatus.svelte";
import { t } from "$lib/i18n/index.svelte";
import { isTauri, openExternal } from "$lib/platform";
import { can } from "$lib/platform/appWindow";
import type { Release } from "$lib/services/githubApi";
import { updater } from "$lib/services/updater.svelte";
import { Peek } from "$lib/ui/peek.svelte";

class AppUpdate {
  readonly peek = new Peek();
  readonly release = $derived(serverStatus.release);
  readonly available = $derived(serverStatus.updateAvailable && !!serverStatus.release);
  readonly here = can.services;
  readonly downloading = $derived(updater.progress !== null);
  readonly offered = $derived(this.here && (this.available || this.downloading));
  readonly installable = $derived(this.available && !!this.release && updater.ready === this.release.tag);
  readonly label = $derived(
    this.downloading
      ? t("CANCEL")
      : this.installable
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
    this.peek.show();
    const updated = await updater.update(target);
    if (updater.ready === target.tag) this.peek.show();
    if (!updated && !updater.cancelled) openExternal(target.url);
  }

  act() {
    if (this.downloading) updater.cancel();
    else if (this.available && this.release) void this.#start(this.release);
    else void this.check();
  }
}

export const appUpdate = new AppUpdate();

$effect.root(() => {
  $effect(() => {
    const tag = appUpdate.available ? appUpdate.release?.tag : null;
    if (tag) void updater.find(tag);
  });
});
