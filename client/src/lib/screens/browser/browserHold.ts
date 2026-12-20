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

const saveEntries = (target: PageHold, handlers: HoldHandlers): FileActionEntry[] => {
  const url = heldUrl(target);
  if (!target.link || !target.image) {
    return [
      { id: "save", run: () => handlers.save(url, downloadName(url)) },
      { id: "saveAs", run: () => handlers.saveAs(url, downloadName(url)) },
    ];
  }
  const image = downloadName(target.image);
  return [
    { id: "saveImage", run: () => handlers.save(target.image, image) },
    { id: "saveImageAs", run: () => handlers.saveAs(target.image, image) },
    { id: "saveLink", run: () => handlers.save(target.link, downloadName(target.link)) },
  ];
};

export const holdActions = (target: PageHold, handlers: HoldHandlers): FileActionEntry[] => {
  const url = heldUrl(target);
  return [
    { id: "newTab", run: () => handlers.newTab(url) },
    { id: "copyLink", run: () => copyText(url) },
    ...(target.image && canCopyImage ? [{ id: "copyImage" as const, run: () => handlers.copyImage(target.image) }] : []),
    ...saveEntries(target, handlers),
    ...(plainTextSharing() ? [{ id: "share" as const, run: () => sharePlainText(url) }] : []),
  ];
};
