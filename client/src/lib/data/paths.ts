const BACKSLASHES = /\\/g;
const TRAILING_SLASHES = /\/+$/;

const normalized = (path: string) => path.replace(BACKSLASHES, "/").replace(TRAILING_SLASHES, "");

export const pathName = (path: string | null | undefined): string | null =>
  (path && normalized(path).split("/").pop()) || null;

export const fileNameOf = (path: string): string => pathName(path) ?? path;

export const parentPath = (path: string): string => {
  const clean = normalized(path);
  return clean.slice(0, Math.max(0, clean.lastIndexOf("/")));
};
