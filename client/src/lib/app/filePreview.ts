import { isArchive } from "$lib/data/format";
import { isPreviewable } from "$lib/data/previewKind";
import { settings } from "$lib/data/settings.svelte";
import { isPackFile } from "$lib/design/packs/schema";
import { copyText } from "$lib/platform/clipboard";
import { layout } from "$lib/platform/layout.svelte";
import { panes } from "$lib/screens/chat/panes.svelte";
import { offerShared } from "$lib/screens/packs/packIntake";
import { relativeFromUrl, sharedApi } from "$lib/services/sharedApi";
import { copyImageEntries, FILE_ACTIONS, fileEntries, type FileActionEntry } from "$lib/ui/sharedFileActions";
import { navigation, type PreviewRequest } from "./navigation.svelte";

export const openFilePreview = (request: PreviewRequest) => {
  if (layout.mobile || settings.chatViewFull || !panes.previewFits || navigation.route !== "/") {
    panes.closePreview();
    navigation.openPreview(request);
    return;
  }
  navigation.preview = request;
  navigation.previewPane = true;
  panes.showPreview();
};

export const openSharedLink = (request: PreviewRequest, otherwise: () => void) => {
  if (isPackFile(request.name)) offerShared(request.url, request.name);
  else if (isPreviewable(request.name)) openFilePreview(request);
  else otherwise();
};

interface SharedLinkUse {
  preview: PreviewRequest;
  attach?: ((relative: string) => void) | null;
  mention?: ((path: string) => void) | null;
}

export const sharedLinkActions = ({ preview, attach = null, mention = null }: SharedLinkUse): FileActionEntry[] => {
  const { url, name, file } = preview;
  const relative = relativeFromUrl(url);
  const actions = [...copyImageEntries(url, name), ...fileEntries(FILE_ACTIONS, file ? { blob: file } : { url }, name)];
  if (isPreviewable(name)) actions.push({ id: "view", run: () => openFilePreview(preview) });
  if (!relative) return actions;
  const absolute = (then: (path: string) => unknown) => () =>
    void sharedApi.absolutePaths([relative]).then((paths) => paths && then(paths[0]));
  if (isArchive(name) && navigation.reaches("/shared")) {
    actions.push({ id: "openInShared", run: () => navigation.openShared(relative) });
  }
  if (attach) actions.push({ id: "attach", run: () => attach(relative) });
  if (mention) actions.push({ id: "mention", run: absolute(mention) });
  actions.push({ id: "copyPath", run: absolute(copyText) });
  return actions;
};

let localUrl: string | null = null;

export const localPreview = (file: Blob, name: string): PreviewRequest => {
  if (localUrl) URL.revokeObjectURL(localUrl);
  localUrl = URL.createObjectURL(file);
  return { url: localUrl, name, onDelete: null, file };
};

export const openLocalPreview = (file: Blob, name: string) => openFilePreview(localPreview(file, name));

export const showGalleryItem = (index: number) => {
  const gallery = navigation.preview?.gallery;
  const item = gallery?.[index];
  if (gallery && item) navigation.preview = { ...item, gallery };
};

export const previewTakesEscape = (event: KeyboardEvent) => event.key === "Escape" && navigation.preview !== null;

export const closeFilePreview = () => {
  if (navigation.previewPane) {
    navigation.endPreview();
    panes.closePreview();
    return;
  }
  navigation.closePreview();
};

export const expandFilePreview = () => {
  const request = navigation.preview;
  if (!request || !navigation.previewPane) return;
  navigation.previewPane = false;
  panes.closePreview();
  navigation.openPreview(request);
};
