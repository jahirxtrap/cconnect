import { servedFileName } from "$lib/services/fileLinks";
import { openChosen } from "$lib/ui/linkOwner";
import { holderUrl, sharedHolderOf } from "$lib/ui/menuSurface";
import { openSharedLink } from "./filePreview";
import { openAside } from "./openViewing";

const MIDDLE_BUTTON = 1;
const OPENER = "a[href]:not([download]), button[data-shared], button[data-opens]";

const openingAt = ({ button, defaultPrevented, target }: MouseEvent): (() => void) | null => {
  if (button !== MIDDLE_BUTTON || defaultPrevented || !(target instanceof Element)) return null;
  const opener = target.closest<HTMLElement>(OPENER);
  if (opener) return () => openChosen(opener);
  const holder = sharedHolderOf(target);
  const url = holder && holderUrl(holder);
  return url ? () => openSharedLink({ url, name: servedFileName(url), onDelete: null }, () => {}) : null;
};

export const holdAutoscroll = (event: MouseEvent) => {
  if (openingAt(event)) event.preventDefault();
};

export const openMiddleClicked = (event: MouseEvent) => {
  const open = openingAt(event);
  if (!open) return;
  event.preventDefault();
  openAside(open);
};
