import arimo from "@fontsource/arimo/unicode.json";
import caladea from "@fontsource/caladea/unicode.json";
import carlito from "@fontsource/carlito/unicode.json";
import cousine from "@fontsource/cousine/unicode.json";
import tinos from "@fontsource/tinos/unicode.json";
import type { FontFaceDeclaration, FontSubstitution } from "@silurus/ooxml/docx";
import files from "virtual:office-fonts";
import { engineUrl } from "$lib/services/engines";

const FAMILIES: Record<string, { name: string; ranges: Record<string, string> }> = {
  arimo: { name: "Arimo", ranges: arimo },
  caladea: { name: "Caladea", ranges: caladea },
  carlito: { name: "Carlito", ranges: carlito },
  cousine: { name: "Cousine", ranges: cousine },
  tinos: { name: "Tinos", ranges: tinos },
};

const FILE = /\/([a-z]+)-([a-z-]+)-(\d+)-(normal|italic)\.woff2$/;

const faceOf = async (path: string, address: string): Promise<FontFaceDeclaration> => {
  const [, family, subset, weight, style] = FILE.exec(path) as RegExpExecArray;
  const { name, ranges } = FAMILIES[family];
  return { family: name, url: await engineUrl(address), weight, style, unicodeRange: ranges[subset] };
};

/** Free fonts with the widths of Office's own, for a machine that has none of those. */
export const officeFaces = (): Promise<FontFaceDeclaration[]> =>
  Promise.all(Object.entries(files).map(([path, address]) => faceOf(path, address)));

export const PLAIN_SUBSTITUTIONS: FontSubstitution[] = [
  { for: "Arial", use: "Arimo" },
  { for: "Helvetica", use: "Arimo" },
  { for: "Times New Roman", use: "Tinos" },
  { for: "Courier New", use: "Cousine" },
];
