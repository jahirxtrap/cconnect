import catalog from "../../../../backend/core/databases/engines.json";
import { isPackFile } from "$lib/design/packs/schema";
import { resolveLang } from "$lib/markdown/highlighter";
import { isArchive } from "./format";
import { mediaExtensions } from "./mediaFormats";
import { extensionOf } from "./paths";

export type OfficeKind = "document" | "sheet" | "slides";

type NamedKind = "image" | "video" | "audio" | "pdf" | OfficeKind | "book" | "markdown" | "database";

export type PreviewKind = NamedKind | "html" | "text" | "drawing";

export type FileKind = NamedKind | "code" | "archive" | "pack" | "text";

export const FILE_KINDS: FileKind[] = [
  "image",
  "video",
  "audio",
  "pdf",
  "document",
  "sheet",
  "slides",
  "book",
  "markdown",
  "code",
  "database",
  "archive",
  "pack",
  "text",
];

const EXTENSIONS: Partial<Record<NamedKind, readonly string[]>> = {
  image: mediaExtensions("image"),
  video: mediaExtensions("video"),
  audio: mediaExtensions("audio"),
  pdf: ["pdf"],
  document: ["docx", "docm", "dotx", "dotm", "doc", "odt", "ott"],
  sheet: ["xlsx", "xlsm", "xltx", "xltm", "xls", "xlt", "ods", "ots"],
  slides: ["pptx", "pptm", "ppsx", "ppsm", "potx", "potm", "ppt", "pps", "odp", "otp"],
  book: ["epub", "mobi", "azw", "azw3", "fb2", "fbz", "cbz"],
  markdown: ["md", "markdown"],
};

const KIND_BY_EXTENSION = new Map(
  (Object.entries(EXTENSIONS) as [NamedKind, readonly string[]][]).flatMap(([kind, extensions]) =>
    extensions.map((extension) => [extension, kind] as const),
  ),
);

const DATABASE_EXTENSIONS = new Set<string>(
  catalog.engines.flatMap((engine): string[] => ("extensions" in engine ? (engine.extensions ?? []) : [])),
);

export const isDatabaseFile = (filename: string): boolean => DATABASE_EXTENSIONS.has(extensionOf(filename));

const MIME_BY_EXTENSION: Record<string, string> = {
  html: "text/html",
  htm: "text/html",
  txt: "text/plain",
  text: "text/plain",
  css: "text/css",
  csv: "text/csv",
  xml: "text/xml",
  js: "application/javascript",
  json: "application/json",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  gif: "image/gif",
  webp: "image/webp",
  avif: "image/avif",
  bmp: "image/bmp",
  svg: "image/svg+xml",
  ico: "image/x-icon",
  pdf: "application/pdf",
  mp4: "video/mp4",
  webm: "video/webm",
  ogv: "video/ogg",
  mov: "video/quicktime",
  mkv: "video/x-matroska",
  mp3: "audio/mpeg",
  wav: "audio/wav",
  ogg: "audio/ogg",
  oga: "audio/ogg",
  opus: "audio/opus",
  m4a: "audio/mp4",
  aac: "audio/aac",
  flac: "audio/flac",
};

export const guessMimeType = (filename: string): string | null =>
  MIME_BY_EXTENSION[extensionOf(filename)] ?? null;

export const acceptsFile = (filename: string, accept: string): boolean => {
  const tokens = accept
    .split(",")
    .map((token) => token.trim().toLowerCase())
    .filter(Boolean);
  if (!tokens.length) return true;
  const name = filename.toLowerCase();
  const mime = guessMimeType(filename);
  return tokens.some((token) =>
    token.startsWith(".")
      ? name.endsWith(token)
      : token.endsWith("/*")
        ? !!mime?.startsWith(token.slice(0, -1))
        : mime === token,
  );
};

const namedKindOf = (filename: string): NamedKind | null =>
  KIND_BY_EXTENSION.get(extensionOf(filename)) ?? (isDatabaseFile(filename) ? "database" : null);

export const previewKindOf = (filename: string): PreviewKind =>
  namedKindOf(filename) ?? (guessMimeType(filename) === "text/html" ? "html" : "text");

const TEXT_KINDS: PreviewKind[] = ["markdown", "text"];

export const readsAsText = (kind: PreviewKind): boolean => TEXT_KINDS.includes(kind);

const OFFICE_KINDS: (PreviewKind | null)[] = ["document", "sheet", "slides"];

export const isOffice = (kind: PreviewKind | null): kind is OfficeKind => OFFICE_KINDS.includes(kind);

export const isPreviewable = (filename: string): boolean =>
  namedKindOf(filename) !== null || guessMimeType(filename) !== null;

export const fileKindOf = (filename: string): FileKind => {
  if (isPackFile(filename)) return "pack";
  if (isArchive(filename)) return "archive";
  const kind = namedKindOf(filename);
  if (kind) return kind;
  return previewKindOf(filename) === "html" || resolveLang(extensionOf(filename)) !== null ? "code" : "text";
};
