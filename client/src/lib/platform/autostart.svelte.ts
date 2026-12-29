import { t } from "$lib/i18n/index.svelte";
import { floatNotice } from "$lib/ui/floatNotice.svelte";

const plugin = () => import("@tauri-apps/plugin-autostart");

class Autostart {
  enabled = $state(false);

  async refresh() {
    const { isEnabled } = await plugin();
    this.enabled = await isEnabled().catch(() => false);
  }

  async toggle() {
    const { enable, disable } = await plugin();
    await (this.enabled ? disable() : enable()).catch(() => floatNotice.tell(t("ACTION_FAILED")));
    await this.refresh();
  }
}

export const autostart = new Autostart();
