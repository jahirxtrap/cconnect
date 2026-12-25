import { LazyLibrary } from "./lazyLibrary.svelte";

export type FrontValue = string | FrontRow[];

export interface FrontRow {
  name: string;
  value: FrontValue;
}

const FRONT = /^---[ \t]*\r?\n([\s\S]*?)\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|$)/;
const FIRST_FIELD = /^(?:\s*(?:#.*)?\r?\n)*["']?[\p{L}\p{N}_][^:\n]*:(?:\s|$)/u;
const DATE_LENGTH = "0000-00-00".length;
const MOST_VALUES = 2000;

export const yaml = new LazyLibrary(async () => (await import("js-yaml")).load);

const plain = (value: unknown): string =>
  value instanceof Date ? value.toISOString().slice(0, DATE_LENGTH) : value === null || value === undefined ? "" : String(value);

const nested = (value: unknown): value is object => typeof value === "object" && value !== null && !(value instanceof Date);

const fieldsOf = (fields: object): FrontRow[] => {
  let left = MOST_VALUES;
  const rowsOf = (value: object): FrontRow[] => Object.entries(value).map(([name, inner]) => ({ name, value: valueOf(inner) }));
  const valueOf = (value: unknown): FrontValue => {
    if (!nested(value)) return plain(value);
    left -= Object.keys(value).length;
    if (left < 0) throw new RangeError("too many values");
    return Array.isArray(value) && !value.some(nested) ? value.map(plain).join(", ") : rowsOf(value);
  };
  return rowsOf(fields);
};

/** The data a text starts with, between two lines of dashes, and what follows it. */
export const splitFront = (markdown: string): { source: string; rest: string } | null => {
  const match = FRONT.exec(markdown);
  return match && FIRST_FIELD.test(match[1]) ? { source: match[1], rest: markdown.slice(match[0].length) } : null;
};

/** The fields of that data, null when it is not a list of them. */
export const frontRows = (read: (source: string) => unknown, source: string): FrontRow[] | null => {
  try {
    const value = read(source);
    return nested(value) && !Array.isArray(value) ? fieldsOf(value) : null;
  } catch {
    return null;
  }
};
