import { downloadName } from "$lib/data/paths";
import { canCopyImage, copyText } from "$lib/platform/clipboard";
import type { PageHold } from "$lib/services/browserSocket";
import { plainTextSharing, sharePlainText } from "$lib/services/sharedFiles";
import type { MenuPoint } from "$lib/ui/menuSurface";
import type { FileActionEntry } from "$lib/ui/sharedFileActions";

export interface HeldTarget extends PageHold {
  at: MenuPoint | null;
}

export interface HoldHandlers {
  newTab: (url: string) => void;
  save: (url: string, filename: string) => unknown;
  saveAs: (url: string, filename: string) => unknown;
  copyImage: (url: string) => unknown;
}

export const heldUrl = (target: PageHold) => target.link || target.image;

export const heldTitle = (target: PageHold) => target.text || heldUrl(target);

export const holdActions = (target: PageHold, handlers: HoldHandlers): FileActionEntry[] => {
  const url = heldUrl(target);
  const name = downloadName(url);
  return [
    { id: "newTab", run: () => handlers.newTab(url) },
    { id: "copyLink", run: () => copyText(url) },
    ...(target.image && canCopyImage ? [{ id: "copyImage" as const, run: () => handlers.copyImage(target.image) }] : []),
    { id: "save", run: () => handlers.save(url, name) },
    { id: "saveAs", run: () => handlers.saveAs(url, name) },
    ...(plainTextSharing() ? [{ id: "share" as const, run: () => sharePlainText(url) }] : []),
  ];
};
