import { navigation } from "$lib/app/navigation.svelte";
import { useHighlight } from "$lib/app/useHighlight.svelte";
import { loads } from "$lib/data/inflight";
import { useRefresh } from "$lib/data/refresh.svelte";
import { serverStatus } from "$lib/data/serverStatus.svelte";
import type { SettingsSection } from "./sections";
import { entryFor, type SettingsEntry } from "./settingsIndex";

export const useSettingsPage = (onSection: (section: SettingsSection) => void, hostsClaude = false) => {
  let query = $state("");
  let hosting = $state<SettingsSection | null>(null);

  const refresh = useRefresh();

  $effect(() => {
    if (refresh.tick === 0) return;
    void loads.track(serverStatus.refresh());
  });

  const highlight = useHighlight((target) => {
    const section = entryFor(target)?.section ?? "about";
    onSection(hostsClaude || (section !== "general" && section !== "claude") ? section : "about");
  });

  return {
    highlight,
    refresh,
    get query() {
      return query;
    },
    get searching() {
      return query.trim().length > 0;
    },
    get hosting() {
      return hosting;
    },
    search(value: string) {
      query = value;
      hosting = null;
    },
    changed() {
      refresh.tick++;
    },
    reveal(entry: SettingsEntry) {
      const elsewhere = entry.section === "claude" && !hostsClaude;
      hosting = entry.dialog !== undefined && !elsewhere ? entry.section : null;
      if (!hosting) query = "";
      if (elsewhere) navigation.openClaude(entry.id);
      else navigation.openSettings(entry.id);
    },
  };
};

export type SettingsPage = ReturnType<typeof useSettingsPage>;
