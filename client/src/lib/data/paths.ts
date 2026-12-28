const BACKSLASHES = /\\/g;
const TRAILING_SLASHES = /\/+$/;

const normalized = (path: string) => path.replace(BACKSLASHES, "/").replace(TRAILING_SLASHES, "");

export const pathName = (path: string | null | undefined): string | null =>
  (path && normalized(path).split("/").pop()) || null;

export const fileNameOf = (path: string): string => pathName(path) ?? path;

export const extensionOf = (filename: string): string => {
  const name = filename.split(/[?#]/)[0];
  const index = name.lastIndexOf(".");
  return index < 0 ? "" : name.slice(index + 1).toLowerCase();
};

const DOT_NAMES = new Set([".", ".."]);

export const plainFileName = (name: string): string => {
  const last = pathName(name) ?? "";
  return DOT_NAMES.has(last) ? "" : last;
};

const DISPOSITION_ENCODED = /filename\*\s*=\s*[^']*'[^']*'([^;]+)/i;
const DISPOSITION_PLAIN = /filename\s*=\s*(?:"([^"]*)"|([^;]+))/i;
const UNSAFE_NAME = /[<>:"/\\|?*\u0000-\u001f]/g;
const FALLBACK_NAME = "download";

const decoded = (text: string) => {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
};

export const encodePath = (path: string) => path.split("/").filter(Boolean).map(encodeURIComponent).join("/");

const PATH_STEPS = [".", ".."];

export const hasSteps = (path: string): boolean => path.split(/[\\/]/).some((part) => PATH_STEPS.includes(part));

export const plainName = (name: string, fallback: string): string => {
  const last = name.split(/[\\/]/).at(-1)?.trim() ?? "";
  return !last || hasSteps(last) ? fallback : last;
};

export const decodePath = (path: string) => path.split("/").map(decoded).join("/");

export const numberedName = (name: string, copy: number): string => {
  if (!copy) return name;
  const dot = name.lastIndexOf(".");
  const stem = dot > 0 ? name.slice(0, dot) : name;
  return `${stem} (${copy})${name.slice(stem.length)}`;
};

const dispositionName = (disposition: string): string => {
  const encoded = DISPOSITION_ENCODED.exec(disposition);
  if (encoded) return decoded(encoded[1].trim());
  const plain = DISPOSITION_PLAIN.exec(disposition);
  return plain ? (plain[1] ?? plain[2] ?? "").trim() : "";
};

const urlName = (url: string): string => {
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "data:") return "";
    return decoded(parsed.pathname.split("/").filter(Boolean).pop() ?? "") || parsed.hostname;
  } catch {
    return "";
  }
};

export const downloadName = (url: string, disposition = "", extension = "", suggested = ""): string => {
  const name =
    (dispositionName(disposition) || suggested || urlName(url)).replace(UNSAFE_NAME, "_").trim() || FALLBACK_NAME;
  return extension && !name.includes(".") ? `${name}.${extension}` : name;
};

export const parentPath = (path: string): string => {
  const clean = normalized(path);
  return clean.slice(0, Math.max(0, clean.lastIndexOf("/")));
};
