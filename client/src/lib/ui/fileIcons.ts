import Ban from "@lucide/svelte/icons/ban";
import BookOpen from "@lucide/svelte/icons/book-open";
import CalendarDays from "@lucide/svelte/icons/calendar-days";
import Captions from "@lucide/svelte/icons/captions";
import File from "@lucide/svelte/icons/file";
import FileArchive from "@lucide/svelte/icons/file-archive";
import FileBox from "@lucide/svelte/icons/file-box";
import FileCode from "@lucide/svelte/icons/file-code";
import FileCog from "@lucide/svelte/icons/file-cog";
import FileDatabase from "@lucide/svelte/icons/file-database";
import FileImage from "@lucide/svelte/icons/file-image";
import FileKey from "@lucide/svelte/icons/file-key";
import FileMusic from "@lucide/svelte/icons/file-music";
import FileText from "@lucide/svelte/icons/file-text";
import FileType from "@lucide/svelte/icons/file-type";
import FileUser from "@lucide/svelte/icons/file-user";
import FileVideoCamera from "@lucide/svelte/icons/file-video-camera";
import Folder from "@lucide/svelte/icons/folder";
import FolderClock from "@lucide/svelte/icons/folder-clock";
import FolderClosed from "@lucide/svelte/icons/folder-closed";
import FolderGit from "@lucide/svelte/icons/folder-git";
import FolderGit2 from "@lucide/svelte/icons/folder-git-2";
import FolderUp from "@lucide/svelte/icons/folder-up";
import Package from "@lucide/svelte/icons/package";
import { hasKnownEnding, listedKind, type FileKind } from "$lib/data/previewKind";
import { TEMP_ROLE } from "$lib/services/sharedApi";
import FileExcelIcon from "./FileExcelIcon.svelte";
import FileMarkdownIcon from "./FileMarkdownIcon.svelte";
import FilePdfIcon from "./FilePdfIcon.svelte";
import FilePowerPointIcon from "./FilePowerPointIcon.svelte";
import FileWordIcon from "./FileWordIcon.svelte";
import FolderDatabasesIcon from "./FolderDatabasesIcon.svelte";
import FolderDevicesIcon from "./FolderDevicesIcon.svelte";
import FolderGenerationsIcon from "./FolderGenerationsIcon.svelte";
import FolderHostsIcon from "./FolderHostsIcon.svelte";
import type { IconSource } from "./icons";

const KIND_ICONS: Record<FileKind, IconSource> = {
  image: FileImage,
  video: FileVideoCamera,
  audio: FileMusic,
  pdf: FilePdfIcon,
  document: FileWordIcon,
  sheet: FileExcelIcon,
  slides: FilePowerPointIcon,
  book: BookOpen,
  markdown: FileMarkdownIcon,
  code: FileCode,
  database: FileDatabase,
  subtitles: Captions,
  calendar: CalendarDays,
  contact: FileUser,
  certificate: FileKey,
  font: FileType,
  model: FileBox,
  app: FileCog,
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
  subtitles: "KIND_SUBTITLES",
  calendar: "KIND_CALENDAR",
  contact: "KIND_CONTACT",
  certificate: "KIND_CERTIFICATE",
  font: "KIND_FONT",
  model: "KIND_MODEL",
  app: "KIND_APP",
  archive: "KIND_ARCHIVE",
  pack: "KIND_PACK",
  text: "KIND_TEXT",
};

export const kindIcon = (kind: FileKind): IconSource => KIND_ICONS[kind];

export const kindLabel = (kind: FileKind): string => KIND_LABELS[kind];

const GITIGNORE = ".gitignore";

export const fileIcon = (name: string, kind: FileKind | null = null): IconSource => {
  if (name.split("/").pop() === GITIGNORE) return Ban;
  const shown = listedKind({ name, kind });
  return shown === "text" && hasKnownEnding(name) ? FileText : KIND_ICONS[shown];
};

export const FILE_ICONS: IconSource[] = [...new Set([Ban, FileText, ...Object.values(KIND_ICONS)])];

export const folderIcon = (path: string, projectKeys: ReadonlySet<string>, uploadDir: string): IconSource => {
  const segments = path.split("/").filter(Boolean);
  const name = segments[segments.length - 1] ?? "";
  if (name === uploadDir) return FolderUp;
  return segments.length === 1 && projectKeys.has(name) ? FolderClosed : Folder;
};

const GIT_DIR = ".git";

export const projectIcon = (path: string, isDir: boolean, isRepo: boolean, kind: FileKind | null = null): IconSource => {
  if (!isDir) return fileIcon(path, kind);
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
  kind: FileKind | null = null,
): IconSource => ROLE_ICONS[role] ?? (isDir ? folderIcon(path, projectKeys, uploadDir) : fileIcon(path, kind));
