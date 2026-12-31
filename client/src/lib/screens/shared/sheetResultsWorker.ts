import init, { Model } from "@ironcalc/wasm-xlsx";
import wasm from "@ironcalc/wasm-xlsx/wasm_bg.wasm?url";
import { strFromU8, strToU8, unzipSync, zipSync, type Unzipped } from "fflate";

interface Result {
  type: string;
  value: string;
}

const scope = self as unknown as {
  postMessage: (message: Uint8Array | null, transfer?: Transferable[]) => void;
  onmessage: ((event: MessageEvent<ArrayBuffer>) => void) | null;
};

const WORKBOOK = "xl/workbook.xml";
const LINKS = "xl/_rels/workbook.xml.rels";
const CALCULATED = "xl/calcChain.xml";
const FOLDER = "xl/";
const SHEET = /^xl\/worksheets\/[^/]+\.xml$/;
const LANGUAGE = "en";
const TEXT = "str";
const MAX_ENTRIES = 4096;
const MAX_ENTRY_BYTES = 128 * 1024 * 1024;
const MAX_INFLATED_BYTES = 256 * 1024 * 1024;

const ATTRIBUTES = `(?:\\s+[\\w:]+\\s*=\\s*(?:"[^"]*"|'[^']*'))*`;
const CELL = new RegExp(`<(\\w+:)?c(${ATTRIBUTES})\\s*>([\\s\\S]*?)</(?:\\w+:)?c>`, "g");
const FORMULA = new RegExp(`<(?:\\w+:)?f${ATTRIBUTES}\\s*(?:/>|>[^<]*</(?:\\w+:)?f>)`);
const VALUE = new RegExp(`<(?:\\w+:)?v${ATTRIBUTES}\\s*>([^<]*)</(?:\\w+:)?v>`);
const SHEET_ENTRY = new RegExp(`<(?:\\w+:)?sheet(${ATTRIBUTES})\\s*/?>`, "g");
const LINK = new RegExp(`<(?:\\w+:)?Relationship(${ATTRIBUTES})\\s*/?>`, "g");
const RECALCULATE = /\sfullCalcOnLoad\s*=\s*["'](?:1|true)["']/;
const TYPE = /\s+t\s*=\s*["'](\w+)["']/;
const REFERENCE = /\sr\s*=\s*["']([A-Z]+\d+)["']/;
const LINK_ID = /\s(?:\w+:)?id\s*=\s*["']([^"']*)["']/i;
const TARGET = /\sTarget\s*=\s*["'](?:\/?xl\/)?([^"']*)["']/;

const UNSOLVED = new Set(["#NAME?", "#N/IMPL!", "#ERROR!", "#CIRC!"]);

const typeOf = (attributes: string) => TYPE.exec(attributes)?.[1] ?? "";

const lacksResult = (attributes: string, content: string) =>
  FORMULA.test(content) && !VALUE.exec(content)?.[1] && typeOf(attributes) !== TEXT;

const unpacked = (workbook: Uint8Array, wanted: (name: string) => boolean = () => true): Unzipped => {
  let entries = 0;
  let inflated = 0;
  return unzipSync(workbook, {
    filter: ({ name, size, originalSize }) => {
      const bytes = Math.max(size, originalSize);
      entries += 1;
      inflated += bytes;
      if (entries > MAX_ENTRIES || bytes > MAX_ENTRY_BYTES || inflated > MAX_INFLATED_BYTES) throw new RangeError(name);
      return wanted(name);
    },
  });
};

const sheetPaths = (parts: Unzipped): string[] => {
  const links = new Map(
    [...strFromU8(parts[LINKS]).matchAll(LINK)].map(([, link]) => [LINK_ID.exec(link)?.[1], `${FOLDER}${TARGET.exec(link)?.[1]}`]),
  );
  return [...strFromU8(parts[WORKBOOK]).matchAll(SHEET_ENTRY)]
    .map(([, sheet]) => links.get(LINK_ID.exec(sheet)?.[1]) ?? "")
    .filter((path) => SHEET.test(path) && path in parts);
};

const incomplete = (workbook: Uint8Array): { stale: boolean } | null => {
  let calculated = false;
  const { [WORKBOOK]: book } = unpacked(workbook, (name) => {
    calculated ||= name === CALCULATED;
    return name === WORKBOOK;
  });
  if (!book) return null;
  const stale = RECALCULATE.test(strFromU8(book));
  if (stale || calculated) return stale ? { stale } : null;
  const sheets = Object.values(unpacked(workbook, (name) => SHEET.test(name)));
  const lacking = sheets.some((sheet) => {
    for (const [, , attributes, content] of strFromU8(sheet).matchAll(CELL)) if (lacksResult(attributes, content)) return true;
    return false;
  });
  return lacking ? { stale } : null;
};

const solved = async (parts: Unzipped): Promise<Map<string, Result>[]> => {
  await init({ module_or_path: wasm });
  const { timeZone } = Intl.DateTimeFormat().resolvedOptions();
  const model = Model.fromXlsx(zipSync(parts, { level: 0 }), "", LANGUAGE, timeZone, LANGUAGE);
  model.evaluate();
  const exported = unpacked(model.toXlsx(), (name) => name === WORKBOOK || name === LINKS || SHEET.test(name));
  return sheetPaths(exported).map((path) => {
    const results = new Map<string, Result>();
    for (const [, , attributes, content] of strFromU8(exported[path]).matchAll(CELL)) {
      const reference = REFERENCE.exec(attributes)?.[1];
      const value = FORMULA.test(content) ? VALUE.exec(content)?.[1] : undefined;
      if (reference && value !== undefined && !UNSOLVED.has(value)) results.set(reference, { type: typeOf(attributes), value });
    }
    return results;
  });
};

const filled = (sheet: string, results: Map<string, Result>, stale: boolean): string =>
  sheet.replace(CELL, (cell, prefix: string | undefined, attributes: string, content: string) => {
    const formula = FORMULA.exec(content)?.[0];
    const result = results.get(REFERENCE.exec(attributes)?.[1] ?? "");
    if (!formula || !result || !(stale || lacksResult(attributes, content))) return cell;
    const name = prefix ?? "";
    const type = result.type ? ` t="${result.type}"` : "";
    return `<${name}c${attributes.replace(TYPE, "")}${type}>${formula}<${name}v>${result.value}</${name}v></${name}c>`;
  });

const calculated = async (workbook: Uint8Array): Promise<Uint8Array | null> => {
  const state = incomplete(workbook);
  if (!state) return null;
  const parts = unpacked(workbook);
  const results = await solved(parts);
  const paths = sheetPaths(parts);
  if (paths.length !== results.length) return null;
  for (const [index, path] of paths.entries()) parts[path] = strToU8(filled(strFromU8(parts[path]), results[index], state.stale));
  return zipSync(parts, { level: 0 });
};

scope.onmessage = ({ data }) =>
  void calculated(new Uint8Array(data)).then(
    (workbook) => scope.postMessage(workbook, workbook ? [workbook.buffer] : []),
    () => scope.postMessage(null),
  );
