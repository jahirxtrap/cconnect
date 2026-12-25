import Ban from "@lucide/svelte/icons/ban";
import BookOpen from "@lucide/svelte/icons/book-open";
import File from "@lucide/svelte/icons/file";
import FileArchive from "@lucide/svelte/icons/file-archive";
import FileCode from "@lucide/svelte/icons/file-code";
import FileDatabase from "@lucide/svelte/icons/file-database";
import FileImage from "@lucide/svelte/icons/file-image";
import FileMusic from "@lucide/svelte/icons/file-music";
import FilePen from "@lucide/svelte/icons/file-pen";
import FileSpreadsheet from "@lucide/svelte/icons/file-spreadsheet";
import FileText from "@lucide/svelte/icons/file-text";
import FileType from "@lucide/svelte/icons/file-type";
import FileVideoCamera from "@lucide/svelte/icons/file-video-camera";
import Folder from "@lucide/svelte/icons/folder";
import FolderClock from "@lucide/svelte/icons/folder-clock";
import FolderClosed from "@lucide/svelte/icons/folder-closed";
import FolderGit from "@lucide/svelte/icons/folder-git";
import FolderGit2 from "@lucide/svelte/icons/folder-git-2";
import FolderUp from "@lucide/svelte/icons/folder-up";
import Package from "@lucide/svelte/icons/package";
import Presentation from "@lucide/svelte/icons/presentation";
import { fileKindOf, type FileKind } from "$lib/data/previewKind";
import { TEMP_ROLE } from "$lib/services/sharedApi";
import FolderDatabasesIcon from "./FolderDatabasesIcon.svelte";
import FolderDevicesIcon from "./FolderDevicesIcon.svelte";
import FolderGenerationsIcon from "./FolderGenerationsIcon.svelte";
import FolderHostsIcon from "./FolderHostsIcon.svelte";
import type { IconSource } from "./icons";

const KIND_ICONS: Record<FileKind, IconSource> = {
  image: FileImage,
  video: FileVideoCamera,
  audio: FileMusic,
  pdf: FileText,
  document: FilePen,
  sheet: FileSpreadsheet,
  slides: Presentation,
  book: BookOpen,
  markdown: FileType,
  code: FileCode,
  database: FileDatabase,
  archive: FileArchive,
  pack: Package,
  text: File,
};

const KIND_LABELS: Record<FileKind, string> = {
  image: "KIND_IMAGE",
  video: "KIND_VIDEO",
  audio: "KIND_AUDIO",
  pdf: "KIND_PDF",
  document: "KIND_DOCUMENT",
  sheet: "KIND_SHEET",
  slides: "KIND_SLIDES",
  book: "KIND_BOOK",
  markdown: "KIND_MARKDOWN",
  code: "KIND_CODE",
  database: "KIND_DATABASE",
  archive: "KIND_ARCHIVE",
  pack: "KIND_PACK",
  text: "KIND_TEXT",
};

export const kindIcon = (kind: FileKind): IconSource => KIND_ICONS[kind];

export const kindLabel = (kind: FileKind): string => KIND_LABELS[kind];

const GITIGNORE = ".gitignore";

export const fileIcon = (name: string): IconSource =>
  name.split("/").pop() === GITIGNORE ? Ban : KIND_ICONS[fileKindOf(name)];

export const FILE_ICONS: IconSource[] = [...new Set([Ban, ...Object.values(KIND_ICONS)])];

export const folderIcon = (path: string, projectKeys: ReadonlySet<string>, uploadDir: string): IconSource => {
  const segments = path.split("/").filter(Boolean);
  const name = segments[segments.length - 1] ?? "";
  if (name === uploadDir) return FolderUp;
  return segments.length === 1 && projectKeys.has(name) ? FolderClosed : Folder;
};

const GIT_DIR = ".git";

export const projectIcon = (path: string, isDir: boolean, isRepo: boolean): IconSource => {
  if (!isDir) return fileIcon(path);
  if (isRepo) return FolderGit2;
  return path.split("/").pop() === GIT_DIR ? FolderGit : Folder;
};

const ROLE_ICONS: Record<string, IconSource> = {
  databases: FolderDatabasesIcon,
  devices: FolderDevicesIcon,
  generations: FolderGenerationsIcon,
  hosts: FolderHostsIcon,
  [TEMP_ROLE]: FolderClock,
};

export const entryIcon = (
  path: string,
  isDir: boolean,
  projectKeys: ReadonlySet<string>,
  uploadDir: string,
  role = "",
): IconSource => ROLE_ICONS[role] ?? (isDir ? folderIcon(path, projectKeys, uploadDir) : fileIcon(path));
