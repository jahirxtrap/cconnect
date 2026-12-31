import { isTouch } from "./index";

export const EDITABLE = "input, textarea, [contenteditable]";

const SELECTABLE = `${EDITABLE}, .selectable`;

const SPACE = /\s/;
const SPACES = /\s+/g;
const SOLID = /\S/;

/** The room an icon takes in a line of text, so the selection is painted over it. */
export const ICON_SPACE = "\u2003\u2009";

/** Keeps an icon on the same line as the word it goes with. */
export const ICON_GLUE = "\u2060";

const withoutIcons = (text: string): string => text.replaceAll(ICON_SPACE, "").replaceAll(ICON_GLUE, "");

export const FORMULA_SOURCE_CLASS = "md-math-source";

const AS_WRITTEN = "data-as-written";

const selectionColor = (node: Element) => getComputedStyle(node, "::selection").backgroundColor;

export const publishSelection = () => {
  const parent = document.createElement("div");
  const child = document.createElement("span");
  parent.className = "selectable";
  parent.append(child);
  document.body.append(parent);
  document.documentElement.toggleAttribute("data-selection-apart", selectionColor(child) !== selectionColor(parent));
  parent.remove();
};

export const matches = (target: EventTarget | null, selector: string) =>
  target instanceof Element && target.closest(selector) !== null;

export const selectableRoot = (node: Node | null) => {
  const host = node instanceof Element ? node : node?.parentElement;
  return host?.closest(SELECTABLE) ?? null;
};

export const selectRange = (range: Range) => {
  const selection = document.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
};

export const rangeOver = (node: Node) => {
  const range = document.createRange();
  range.selectNodeContents(node);
  return range;
};

export const selectContents = (node: Node) => selectRange(rangeOver(node));

const showAsWritten = (written: boolean) => document.documentElement.toggleAttribute(AS_WRITTEN, written);

/** Leaves the icons out of what a copy takes, and each formula as it was written. */
export const copyAsWritten = () => {
  showAsWritten(true);
  setTimeout(() => showAsWritten(false));
};

const holdsFormula = (selection: Selection): boolean => {
  if (!selection.rangeCount) return false;
  const { commonAncestorContainer: node } = selection.getRangeAt(0);
  const host = node instanceof Element ? node : node.parentElement;
  return !!host?.closest(`:has(> .${FORMULA_SOURCE_CLASS})`) || !!host?.querySelector(`.${FORMULA_SOURCE_CLASS}`);
};

export const selectedText = (): string => {
  const selection = document.getSelection();
  if (!selection || selection.isCollapsed) return "";
  if (!holdsFormula(selection)) return withoutIcons(selection.toString());
  showAsWritten(true);
  const text = withoutIcons(selection.toString());
  showAsWritten(false);
  return text;
};

export const userSelectOf = (element: Element): string => {
  const style = getComputedStyle(element);
  return style.userSelect || style.webkitUserSelect || "auto";
};

export const selectableElement = (element: Element): boolean => {
  for (let node: Element | null = element; node; node = node.parentElement) {
    const value = userSelectOf(node);
    if (value !== "auto") return value !== "none";
  }
  return true;
};

const textsUnder = (root: Node): Text[] => {
  if (root instanceof Text) return [root];
  const texts: Text[] = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) texts.push(node as Text);
  return texts;
};

export const tightRange = (range: Range): Range => {
  let first: [Text, number] | null = null;
  let last: [Text, number] | null = null;
  const allowed = new Map<Element, boolean>();
  for (const node of textsUnder(range.commonAncestorContainer)) {
    const parent = node.parentElement;
    if (!parent || !range.intersectsNode(node)) continue;
    if (!allowed.has(parent)) allowed.set(parent, selectableElement(parent));
    if (!allowed.get(parent)) continue;
    const from = node === range.startContainer ? range.startOffset : 0;
    const to = node === range.endContainer ? range.endOffset : node.data.length;
    const part = node.data.slice(from, to);
    const lead = part.search(SOLID);
    if (lead < 0) continue;
    first ??= [node, from + lead];
    last = [node, from + part.trimEnd().length];
  }
  if (!first || !last) return range.cloneRange();
  const tight = document.createRange();
  tight.setStart(first[0], first[1]);
  tight.setEnd(last[0], last[1]);
  return tight;
};

export const tightenSelection = () => {
  const selection = document.getSelection();
  if (!selection || selection.isCollapsed || !selection.rangeCount || matches(document.activeElement, EDITABLE)) return;
  const range = selection.getRangeAt(0);
  const tight = tightRange(range);
  const moved =
    tight.compareBoundaryPoints(Range.START_TO_START, range) !== 0 ||
    tight.compareBoundaryPoints(Range.END_TO_END, range) !== 0;
  if (moved) selectRange(tight);
};

interface Cover {
  held: Range | null;
}

const covers: Cover[] = [];

const takeSelection = (): Range | null => {
  const selection = document.getSelection();
  if (!isTouch || !selection || selection.isCollapsed || !selection.rangeCount || matches(document.activeElement, EDITABLE)) {
    return null;
  }
  const held = selection.getRangeAt(0).cloneRange();
  selection.removeAllRanges();
  return held;
};

const putSelection = (held: Range) => {
  const now = document.getSelection();
  if (now && !now.isCollapsed) return;
  if (held.startContainer.isConnected && held.endContainer.isConnected) selectRange(held);
};

export const coverSelection = (): (() => void) => {
  const cover: Cover = { held: takeSelection() };
  covers.push(cover);
  return () => {
    const index = covers.indexOf(cover);
    if (index < 0) return;
    covers.splice(index, 1);
    const above = covers[index];
    if (above) above.held = cover.held;
    else if (cover.held) putSelection(cover.held);
  };
};

const copiable = (element: Element) => element.getClientRects().length > 0 && selectableElement(element);

export const findText = (roots: Node[], text: string): Range | null => {
  const wanted = text.replace(SPACES, "");
  if (!wanted) return null;
  const seen = new Map<Element, boolean>();
  const marks: [Text, number][] = [];
  let flat = "";
  for (const root of roots) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
      const parent = node.parentElement;
      if (!parent) continue;
      if (!seen.has(parent)) seen.set(parent, copiable(parent));
      if (!seen.get(parent)) continue;
      for (let at = 0; at < node.data.length; at++) {
        if (SPACE.test(node.data[at])) continue;
        flat += node.data[at];
        marks.push([node, at]);
      }
    }
  }
  const start = flat.indexOf(wanted);
  if (start < 0) return null;
  const [first, from] = marks[start];
  const [last, to] = marks[start + wanted.length - 1];
  const range = document.createRange();
  range.setStart(first, from);
  range.setEnd(last, to + 1);
  return range;
};
