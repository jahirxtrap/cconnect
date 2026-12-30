import { isArchive } from "$lib/data/archives";
import type { GalleryFile } from "$lib/data/chatModels";
import { fileKindOf, isPreviewable } from "$lib/data/previewKind";
import { OPEN_PLACES, type OpenPlace } from "$lib/data/settings.svelte";
import { isPackFile } from "$lib/design/packs/schema";
import { t } from "$lib/i18n/index.svelte";
import { copyText } from "$lib/platform/clipboard";
import { DeviceFile } from "$lib/platform/deviceFile";
import { panes } from "$lib/screens/chat/panes.svelte";
import { offerShared } from "$lib/screens/packs/packIntake";
import { servedFileName } from "$lib/services/fileLinks";
import { projectFileOf } from "$lib/services/projectFilesApi";
import { relativeFromUrl, sharedApi } from "$lib/services/sharedApi";
import { floatNotice } from "$lib/ui/floatNotice.svelte";
import { copyImageEntries, FILE_ACTIONS, fileEntries, type FileActionEntry } from "$lib/ui/sharedFileActions";
import { navigation, type PreviewRequest } from "./navigation.svelte";
import { offersPlaces, openViewing } from "./openViewing";
import { viewer } from "./viewer.svelte";

export const openFilePreview = (request: PreviewRequest, place: OpenPlace | null = null) =>
  openViewing({ kind: "preview", request }, place);

export const openFile = (url: string, name: string, gallery: GalleryFile[] = [], place: OpenPlace | null = null) =>
  openFilePreview(
    {
      url,
      name,
      onDelete: null,
      gallery: gallery.length > 1 ? gallery.map((file) => ({ ...file, onDelete: null })) : null,
    },
    place,
  );

export const viewAction = (open: (place: OpenPlace | null) => unknown): FileActionEntry => ({
  id: "view",
  run: () => open(null),
  items: offersPlaces() ? OPEN_PLACES.map((place) => ({ id: place, run: () => open(place) })) : undefined,
});

export const openSharedLink = (request: PreviewRequest, otherwise: () => void) => {
  if (isPackFile(request.name)) offerShared(request.url, request.name);
  else if (isPreviewable(fileKindOf(request.name))) openFilePreview(request);
  else otherwise();
};

/** Opens a file a text links to, where the project's files are read when it is one of them. */
export const openLinkedFile = (url: string) => {
  const project = projectFileOf(url);
  const shown = navigation.viewing ?? viewer.at(panes.focused)?.viewing;
  if (project && shown?.kind === "file") openViewing({ kind: "file", file: { ...project, status: "" } });
  else openFile(url, servedFileName(url));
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
  if (isPreviewable(fileKindOf(name))) actions.push(viewAction((place) => openFilePreview(preview, place)));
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

const localUrls = new Set<string>();

const revokeClosed = () => {
  const opened = [...navigation.opened, ...viewer.opened].map((viewing) => (viewing.kind === "preview" ? viewing.request.url : null));
  for (const url of [...localUrls]) {
    if (opened.includes(url)) continue;
    URL.revokeObjectURL(url);
    localUrls.delete(url);
  }
};

export const localPreview = (file: Blob, name: string): PreviewRequest => {
  revokeClosed();
  const url = URL.createObjectURL(file);
  localUrls.add(url);
  return { url, name, onDelete: null, file };
};

export const openLocalPreview = async (file: Blob | DeviceFile, name: string) => {
  try {
    openFilePreview(localPreview(file instanceof DeviceFile ? await file.content() : file, name));
  } catch {
    floatNotice.tell(t("ACTION_FAILED"));
  }
};

export const viewerTakesEscape = (event: KeyboardEvent) => event.key === "Escape" && navigation.viewing !== null;
