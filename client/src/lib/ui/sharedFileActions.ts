import AppWindow from "@lucide/svelte/icons/app-window";
import AtSign from "@lucide/svelte/icons/at-sign";
import CalendarClock from "@lucide/svelte/icons/calendar-clock";
import Copy from "@lucide/svelte/icons/copy";
import CopyPlus from "@lucide/svelte/icons/copy-plus";
import Download from "@lucide/svelte/icons/download";
import ExternalLink from "@lucide/svelte/icons/external-link";
import Eye from "@lucide/svelte/icons/eye";
import FolderArchive from "@lucide/svelte/icons/folder-archive";
import FolderDown from "@lucide/svelte/icons/folder-down";
import FolderInput from "@lucide/svelte/icons/folder-input";
import FolderOpen from "@lucide/svelte/icons/folder-open";
import HardDriveDownload from "@lucide/svelte/icons/hard-drive-download";
import ImageDown from "@lucide/svelte/icons/image-down";
import Info from "@lucide/svelte/icons/info";
import Link2 from "@lucide/svelte/icons/link-2";
import Package from "@lucide/svelte/icons/package";
import PackageOpen from "@lucide/svelte/icons/package-open";
import Paperclip from "@lucide/svelte/icons/paperclip";
import Pencil from "@lucide/svelte/icons/pencil";
import Save from "@lucide/svelte/icons/save";
import Share2 from "@lucide/svelte/icons/share-2";
import Trash from "@lucide/svelte/icons/trash";
import { previewKindOf } from "$lib/data/previewKind";
import { OPEN_PLACES } from "$lib/data/settings.svelte";
import { canCopyImage, copyImage } from "$lib/platform/clipboard";
import { drawableUrl, fetchFile } from "$lib/services/mediaSource";
import {
  downloadShared,
  openFileExternally,
  openSharedExternally,
  saveFileAs,
  saveFileToDownloads,
  saveSharedAs,
  shareFile,
  shareShared,
} from "$lib/services/sharedFiles";
import type { IconSource } from "./icons";
import { OPEN_PLACE_LOOK } from "./openPlaces";
import { TEXT_ACTION_ICONS } from "./textActions";

const FILE_ACTION_ORDER = [
  "reply",
  "newTab",
  "copyLink",
  "copyImage",
  "info",
  "bring",
  "extract",
  "install",
  "view",
  ...OPEN_PLACES,
  "openInShared",
  "external",
  "expiry",
  "rename",
  "move",
  "copy",
  "duplicate",
  "compress",
  "save",
  "saveAs",
  "saveImage",
  "saveImageAs",
  "saveLink",
  "saveToShared",
  "share",
  "attach",
  "mention",
  "link",
  "copyPath",
  "delete",
] as const;

export type FileActionId = (typeof FILE_ACTION_ORDER)[number];

export const FILE_ACTION_LOOK: Record<FileActionId, { label: string; icon: IconSource }> = {
  reply: { label: "REPLY", icon: TEXT_ACTION_ICONS.reply },
  newTab: { label: "OPEN_IN_NEW_TAB", icon: AppWindow },
  copyLink: { label: "COPY_LINK", icon: Link2 },
  copyImage: { label: "COPY_IMAGE", icon: Copy },
  info: { label: "INFORMATION", icon: Info },
  bring: { label: "BRING_HERE", icon: HardDriveDownload },
  extract: { label: "EXTRACT", icon: PackageOpen },
  install: { label: "PACK_INSTALL", icon: Package },
  view: { label: "VIEW", icon: Eye },
  ...OPEN_PLACE_LOOK,
  openInShared: { label: "OPEN_IN_SHARED", icon: FolderOpen },
  external: { label: "OPEN_EXTERNALLY", icon: ExternalLink },
  expiry: { label: "CHANGE_EXPIRY", icon: CalendarClock },
  rename: { label: "RENAME", icon: Pencil },
  move: { label: "MOVE", icon: FolderInput },
  copy: { label: "COPY", icon: Copy },
  duplicate: { label: "DUPLICATE", icon: CopyPlus },
  compress: { label: "COMPRESS", icon: FolderArchive },
  save: { label: "SAVE", icon: Download },
  saveAs: { label: "SAVE_AS", icon: Save },
  saveImage: { label: "SAVE_IMAGE", icon: ImageDown },
  saveImageAs: { label: "SAVE_IMAGE_AS", icon: Save },
  saveLink: { label: "SAVE_LINK", icon: Download },
  saveToShared: { label: "SAVE_TO_SHARED", icon: FolderDown },
  share: { label: "SHARE", icon: Share2 },
  attach: { label: "ATTACH_TO_CHAT", icon: Paperclip },
  mention: { label: "MENTION_IN_CHAT", icon: AtSign },
  link: { label: "LINK_TO_SHARED", icon: Link2 },
  copyPath: { label: "COPY_PATH", icon: Copy },
  delete: { label: "DELETE", icon: Trash },
};

export interface FileActionEntry {
  id: FileActionId;
  run: () => unknown;
  items?: FileActionEntry[];
}

export const inFileOrder = <T extends { id: FileActionId }>(entries: readonly T[]): T[] =>
  [...entries].sort((one, other) => FILE_ACTION_ORDER.indexOf(one.id) - FILE_ACTION_ORDER.indexOf(other.id));

export type FileSource = { url: string } | { blob: Blob };

export interface FileAction {
  id: FileActionId;
  run: (source: FileSource, filename: string) => unknown;
}

const either =
  (fromUrl: (url: string, filename: string) => unknown, fromBlob: (filename: string, blob: Blob) => unknown) =>
  (source: FileSource, filename: string) =>
    "url" in source ? fromUrl(source.url, filename) : fromBlob(filename, source.blob);

export const OPEN_EXTERNALLY_ACTION: FileAction = {
  id: "external",
  run: either(openSharedExternally, openFileExternally),
};

export const FILE_ACTIONS: readonly FileAction[] = inFileOrder([
  { id: "save", run: either(downloadShared, saveFileToDownloads) },
  { id: "saveAs", run: either(saveSharedAs, saveFileAs) },
  OPEN_EXTERNALLY_ACTION,
  { id: "share", run: either(shareShared, shareFile) },
]);

export const fileEntries = (actions: readonly FileAction[], source: FileSource, filename: string): FileActionEntry[] =>
  actions.map((action) => ({ id: action.id, run: () => action.run(source, filename) }));

export const copyImageEntries = (url: string, filename: string): FileActionEntry[] =>
  canCopyImage && previewKindOf(filename) === "image"
    ? [{ id: "copyImage", run: () => copyImage(fetchFile(drawableUrl(url)).then((response) => response.blob())) }]
    : [];
