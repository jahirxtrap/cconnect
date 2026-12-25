import arimo from "@fontsource/arimo/unicode.json";
import caladea from "@fontsource/caladea/unicode.json";
import carlito from "@fontsource/carlito/unicode.json";
import cousine from "@fontsource/cousine/unicode.json";
import tinos from "@fontsource/tinos/unicode.json";
import type { FontFaceDeclaration, FontSubstitution } from "@silurus/ooxml/docx";

const FAMILIES: Record<string, { name: string; ranges: Record<string, string> }> = {
  arimo: { name: "Arimo", ranges: arimo },
  caladea: { name: "Caladea", ranges: caladea },
  carlito: { name: "Carlito", ranges: carlito },
  cousine: { name: "Cousine", ranges: cousine },
  tinos: { name: "Tinos", ranges: tinos },
};

const FILE = /\/([a-z]+)-([a-z-]+)-(\d+)-(normal|italic)\.woff2$/;

const files = import.meta.glob<string>(
  "/node_modules/@fontsource/{arimo,caladea,carlito,cousine,tinos}/files/*-{latin,latin-ext,cyrillic,greek}-{400,700}-{normal,italic}.woff2",
  { query: "?url&no-inline", import: "default", eager: true },
);

/** Free fonts with the widths of Office's own, for a machine that has none of those. */
export const OFFICE_FACES: FontFaceDeclaration[] = Object.entries(files).flatMap(([path, url]) => {
  const [, family, subset, weight, style] = FILE.exec(path) ?? [];
  if (!family) return [];
  const { name, ranges } = FAMILIES[family];
  return [{ family: name, url: new URL(url, location.href).href, weight, style, unicodeRange: ranges[subset] }];
});

export const PLAIN_SUBSTITUTIONS: FontSubstitution[] = [
  { for: "Arial", use: "Arimo" },
  { for: "Helvetica", use: "Arimo" },
  { for: "Times New Roman", use: "Tinos" },
  { for: "Courier New", use: "Cousine" },
];
