import { getContext, setContext } from "svelte";
import type { DiffLine } from "$lib/data/chatModels";
import { linesIn, partOfEdit, textOfLines } from "$lib/data/diffLines";
import type { ReplyMark } from "$lib/data/replyTo";
import { rangeOver, tightRange } from "$lib/platform/selection";

export interface ShownEdit {
  id: string;
  path: string;
  diffLines: DiffLine[];
}

type ReplyToEdit = (id: string, part: string) => void;

const EDIT_REPLIES = Symbol("edit-replies");
const ROW = "[data-diff-line]";

const shown = new Map<Element, ShownEdit>();

export const provideEditReplies = (reply: () => ReplyToEdit | null) => setContext(EDIT_REPLIES, reply);

export const editReplies = (): (() => ReplyToEdit | null) =>
  getContext<(() => ReplyToEdit | null) | undefined>(EDIT_REPLIES) ?? (() => null);

export const showsEdit = (edit: ShownEdit | null) => (node: Element) => {
  if (!edit) return;
  shown.set(node, edit);
  return () => {
    shown.delete(node);
  };
};

const rowsOf = (host: Element) => [...host.querySelectorAll<HTMLElement>(ROW)];

export const editIn = (range: Range): ReplyMark | null => {
  const [host, edit] = [...shown].find(([node]) => node.contains(range.commonAncestorContainer)) ?? [];
  if (!host || !edit) return null;
  const rows = rowsOf(host);
  const chosen = edit.diffLines.filter((_, index) => rows[index] && range.intersectsNode(rows[index]));
  return textOfLines(chosen) ? { id: edit.id, part: partOfEdit(edit.path, edit.diffLines, chosen) } : null;
};

export const editRange = (id: string, wanted: DiffLine[]): Range | null => {
  const [host, edit] = [...shown].find(([, one]) => one.id === id) ?? [];
  const found = edit && linesIn(edit.diffLines, wanted);
  const rows = host ? rowsOf(host) : [];
  if (!found || !rows[found.last]) return null;
  const range = rangeOver(rows[found.first]);
  range.setEndAfter(rows[found.last]);
  return tightRange(range);
};
