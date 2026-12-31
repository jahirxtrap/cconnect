import { clicksAside, MAIN_BUTTON, MIDDLE_BUTTON } from "$lib/platform/shortcuts.svelte";
import { servedFileName } from "$lib/services/fileLinks";
import { openChosen } from "$lib/ui/linkOwner";
import { holderUrl, sharedHolderOf } from "$lib/ui/menuSurface";
import { openSharedLink } from "./filePreview";
import { openAside } from "./openViewing";

const OPENER = "a[href]:not([download]), button[data-shared], button[data-opens]";

const openingAt = (event: MouseEvent): (() => void) | null => {
  const { defaultPrevented, target } = event;
  if (!clicksAside(event) || defaultPrevented || !(target instanceof Element)) return null;
  const opener = target.closest<HTMLElement>(OPENER);
  if (opener) return () => openChosen(opener);
  const holder = sharedHolderOf(target);
  const button = event.button === MAIN_BUTTON ? target.closest<HTMLElement>("button") : null;
  if (holder && button) return () => button.click();
  const url = holder && holderUrl(holder);
  return url ? () => openSharedLink({ url, name: servedFileName(url), onDelete: null }, () => {}) : null;
};

export const holdAutoscroll = (event: MouseEvent) => {
  if (event.button === MIDDLE_BUTTON && openingAt(event)) event.preventDefault();
};

export const openAsideClicked = (event: MouseEvent) => {
  const open = openingAt(event);
  if (!open) return;
  event.preventDefault();
  event.stopPropagation();
  openAside(open);
};
