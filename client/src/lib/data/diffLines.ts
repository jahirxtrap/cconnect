import type { DiffKind, DiffLine } from "./chatModels";

export interface LineCounts {
  added: number;
  removed: number;
}

export interface FileEdit extends LineCounts {
  path: string;
  lines: DiffLine[];
}

const HEAD = /^\+\+\+ ([^\n]+?)(?: \(\+(\d+) -(\d+)\))?(?:\n([\s\S]+))?$/;

export const DIFF_PREFIX: Record<DiffKind, string> = { header: "", hunk: "", add: "+", del: "-", ctx: " " };

const KIND_OF: Record<string, DiffKind> = { "+": "add", "-": "del" };

const isContent = (line: DiffLine) => DIFF_PREFIX[line.kind] !== "";

export const countsOf = (lines: DiffLine[]): LineCounts => ({
  added: lines.filter((line) => line.kind === "add").length,
  removed: lines.filter((line) => line.kind === "del").length,
});

export const textOfLines = (diffLines: DiffLine[]): string =>
  diffLines.filter(isContent).map((line) => `${DIFF_PREFIX[line.kind]}${line.text}`).join("\n");

export const partOfEdit = (path: string, diffLines: DiffLine[], chosen: DiffLine[] = diffLines): string => {
  const lines = chosen.filter(isContent);
  const { added, removed } = countsOf(diffLines);
  if (lines.length === diffLines.filter(isContent).length) return `+++ ${path} (+${added} -${removed})`;
  return `+++ ${path}\n${textOfLines(lines)}`;
};

export const editOfPart = (part: string | null): FileEdit | null => {
  const found = part && HEAD.exec(part);
  if (!found) return null;
  const [, path, added, removed, body] = found;
  if (added === undefined && body === undefined) return null;
  const lines = (body?.split("\n") ?? []).map((row): DiffLine => ({ kind: KIND_OF[row[0]] ?? "ctx", text: row.slice(1) }));
  return { path, lines, ...(body === undefined ? { added: Number(added), removed: Number(removed) } : countsOf(lines)) };
};

const sameLine = (one: DiffLine | undefined, other: DiffLine) =>
  one?.kind === other.kind && one.text.trimEnd() === other.text.trimEnd();

export const linesIn = (diffLines: DiffLine[], wanted: DiffLine[]): { first: number; last: number } | null => {
  if (!wanted.length) return null;
  const rows = diffLines.map((line, index) => ({ line, index })).filter(({ line }) => isContent(line));
  const at = rows.findIndex((_, from) => wanted.every((line, step) => sameLine(rows[from + step]?.line, line)));
  return at < 0 ? null : { first: rows[at].index, last: rows[at + wanted.length - 1].index };
};
