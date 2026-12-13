import { useHighlight } from "$lib/app/useHighlight.svelte";
import { layout } from "$lib/platform/layout.svelte";
import type { SettingsSection } from "./sections";
import { entryFor, type SettingsDialog, type SettingsEntry } from "./settingsIndex";

export const useSettingsDialog = (
  section: SettingsSection,
  open: (dialog: SettingsDialog, entry: SettingsEntry) => void,
  mobileRows: readonly SettingsDialog[] = [],
) =>
  useHighlight((target) => {
    const entry = entryFor(target);
    if (entry?.section !== section) return;
    const dialog = entry.dialog ?? (layout.mobile ? mobileRows.find((id) => id === target) : undefined);
    if (dialog) open(dialog, entry);
  });
