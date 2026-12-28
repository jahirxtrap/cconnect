import { isArchive } from "$lib/data/archives";
import { fileKindOf, isPreviewable } from "$lib/data/previewKind";
import { settings } from "$lib/data/settings.svelte";
import { isPackFile } from "$lib/design/packs/schema";
import { t } from "$lib/i18n/index.svelte";
import { copyText } from "$lib/platform/clipboard";
import { DeviceFile } from "$lib/platform/deviceFile";
import { layout } from "$lib/platform/layout.svelte";
import { panes } from "$lib/screens/chat/panes.svelte";
import { offerShared } from "$lib/screens/packs/packIntake";
import { servedFileName } from "$lib/services/fileLinks";
import { projectFileOf } from "$lib/services/projectFilesApi";
import { relativeFromUrl, sharedApi } from "$lib/services/sharedApi";
import { floatNotice } from "$lib/ui/floatNotice.svelte";
import { copyImageEntries, FILE_ACTIONS, fileEntries, type FileActionEntry } from "$lib/ui/sharedFileActions";
import { navigation, type PreviewRequest } from "./navigation.svelte";
import { opened, openProjectFile } from "./viewer.svelte";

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
  else if (isPreviewable(fileKindOf(request.name))) openFilePreview(request);
  else otherwise();
};

/** Opens a file a text links to, where the project's files are read when it is one of them. */
export const openLinkedFile = (url: string) => {
  const project = projectFileOf(url);
  if (project && opened.path !== null) openProjectFile(project.project, project.path, "");
  else openFilePreview({ url, name: servedFileName(url), onDelete: null });
};

interface SharedLinkUse {
  preview: PreviewRequest;
  attach?: ((relative: string) => void) | null;
  mention?: ((path: string) => void) | null;
  reply?: (() => void) | null;
}

export const sharedLinkActions = ({ preview, attach = null, mention = null, reply = null }: SharedLinkUse): FileActionEntry[] => {
  const { url, name, file } = preview;
  const relative = relativeFromUrl(url);
  const actions = [...copyImageEntries(url, name), ...fileEntries(FILE_ACTIONS, file ? { blob: file } : { url }, name)];
  if (isPreviewable(fileKindOf(name))) actions.push({ id: "view", run: () => openFilePreview(preview) });
  if (reply) actions.push({ id: "reply", run: reply });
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

export const openLocalPreview = async (file: Blob | DeviceFile, name: string) => {
  try {
    openFilePreview(localPreview(file instanceof DeviceFile ? await file.content() : file, name));
  } catch {
    floatNotice.tell(t("ACTION_FAILED"));
  }
};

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
  panes.closePreview();
  navigation.openPreview(request);
};
