import catalog from "../../../../backend/core/databases/engines.json";
import contents from "../../../../backend/core/files/contents.json";
import { isPackFile } from "$lib/design/packs/schema";
import { languageOf } from "$lib/markdown/highlighter";
import { isArchive } from "./archives";
import { mediaExtensions } from "./mediaFormats";
import { extensionOf } from "./paths";

export type OfficeKind = "document" | "sheet" | "slides";

const VIEWED_KINDS = ["image", "video", "audio", "pdf", "document", "sheet", "slides", "book", "markdown", "database"] as const;

const CLOSED_KINDS = ["font", "model", "app", "archive", "pack"] as const;

type ViewedKind = (typeof VIEWED_KINDS)[number];

type ClosedKind = (typeof CLOSED_KINDS)[number];

export type PreviewKind = ViewedKind | "html" | "text" | "drawing";

export type FileKind = ViewedKind | ClosedKind | "code" | "subtitles" | "calendar" | "contact" | "certificate" | "text";

export const FILE_KINDS: FileKind[] = [
  "image",
  "video",
  "audio",
  "subtitles",
  "pdf",
  "document",
  "sheet",
  "slides",
  "book",
  "markdown",
  "code",
  "database",
  "calendar",
  "contact",
  "certificate",
  "font",
  "model",
  "app",
  "archive",
  "pack",
  "text",
];

const EXTENSIONS: Partial<Record<FileKind, readonly string[]>> = {
  image: mediaExtensions("image"),
  video: mediaExtensions("video"),
  audio: mediaExtensions("audio"),
  subtitles: ["srt", "vtt", "ass", "ssa", "sub", "sbv", "lrc"],
  pdf: ["pdf"],
  document: ["docx", "docm", "dotx", "dotm", "doc", "odt", "ott", "rtf"],
  sheet: ["xlsx", "xlsm", "xltx", "xltm", "xls", "xlt", "ods", "ots"],
  slides: ["pptx", "pptm", "ppsx", "ppsm", "potx", "potm", "ppt", "pps", "odp", "otp"],
  book: ["epub", "mobi", "azw", "azw3", "fb2", "fbz", "cbz"],
  markdown: ["md", "markdown"],
  calendar: ["ics", "ical", "ifb"],
  contact: ["vcf", "vcard"],
  certificate: ["pem", "crt", "cer", "der", "csr", "crl", "key", "pub", "p7b", "p7c", "p8", "p12", "pfx", "jks", "keystore", "asc", "gpg"],
  font: ["ttf", "otf", "ttc", "otc", "woff", "woff2", "eot"],
  model: ["stl", "obj", "3mf", "glb", "gltf", "ply", "fbx", "dae", "step", "stp", "blend", "usdz", "3ds"],
  text: ["txt", "text", "log"],
  app: ["exe", "msi", "msix", "msixbundle", "appx", "apk", "apks", "xapk", "aab", "ipa", "dmg", "pkg", "deb", "rpm", "appimage", "flatpak", "snap"],
};

const KIND_BY_EXTENSION = new Map(
  (Object.entries(EXTENSIONS) as [FileKind, readonly string[]][]).flatMap(([kind, extensions]) =>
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

const namedKindOf = (filename: string): FileKind | null =>
  KIND_BY_EXTENSION.get(extensionOf(filename)) ?? (isDatabaseFile(filename) ? "database" : null);

const isViewed = (kind: FileKind | null): kind is ViewedKind => VIEWED_KINDS.includes(kind as ViewedKind);

export const previewKindOf = (filename: string): PreviewKind => {
  const kind = namedKindOf(filename);
  if (isViewed(kind)) return kind;
  return guessMimeType(filename) === "text/html" ? "html" : "text";
};

const TEXT_KINDS: PreviewKind[] = ["markdown", "text"];

export const readsAsText = (kind: PreviewKind): boolean => TEXT_KINDS.includes(kind);

const OFFICE_KINDS: (PreviewKind | null)[] = ["document", "sheet", "slides"];

export const isOffice = (kind: PreviewKind | null): kind is OfficeKind => OFFICE_KINDS.includes(kind);

export const fileKindOf = (filename: string): FileKind => {
  if (isPackFile(filename)) return "pack";
  if (isArchive(filename)) return "archive";
  const kind = namedKindOf(filename);
  if (kind) return kind;
  return previewKindOf(filename) === "html" || languageOf(filename) !== null ? "code" : "text";
};

export const hasKnownEnding = (filename: string): boolean =>
  namedKindOf(filename) !== null || fileKindOf(filename) !== "text";

export const toFileKind = (told: unknown): FileKind | null => FILE_KINDS.find((kind) => kind === told) ?? null;

export const viewedKind = (kind: FileKind | null): PreviewKind | null => (isViewed(kind) ? kind : null);

interface NamedFile {
  name: string;
  kind: FileKind | null;
}

/** What a listed file is: what the server read in it when several formats share its extension. */
export const listedKind = ({ name, kind }: NamedFile): FileKind => kind ?? fileKindOf(name);

export const isPreviewable = (kind: FileKind): boolean => !CLOSED_KINDS.includes(kind as ClosedKind);

const AMBIGUOUS_EXTENSIONS = new Set(contents.ambiguous);

/** Whether a name leaves open what the file is, so its first bytes have to say it. */
export const isUnsure = (filename: string): boolean =>
  AMBIGUOUS_EXTENSIONS.has(extensionOf(filename)) || fileKindOf(filename) === "text";
