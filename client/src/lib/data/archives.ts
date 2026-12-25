import formats from "../../../../backend/core/archives/formats.json";

const SUFFIXES = Object.values(formats)
  .flat()
  .map((suffix) => `.${suffix}`)
  .sort((a, b) => b.length - a.length);

const suffixOf = (name: string): string => {
  const lower = name.toLowerCase();
  return SUFFIXES.find((suffix) => lower.endsWith(suffix)) ?? "";
};

export const isArchive = (name: string): boolean => suffixOf(name) !== "";

export const archiveStem = (name: string): string => name.slice(0, name.length - suffixOf(name).length);

/** What a file is called without its extension, the whole `.tar.gz` of one that has two. */
export const stemOf = (name: string): string => {
  if (isArchive(name)) return archiveStem(name);
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(0, dot) : name;
};
