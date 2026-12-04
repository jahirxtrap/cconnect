export const EDITABLE = "input, textarea, [contenteditable]";

export const SELECTABLE = `${EDITABLE}, .selectable`;

const SPACE = /\s/;
const SPACES = /\s+/g;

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

const copiable = (element: Element) =>
  element.getClientRects().length > 0 && getComputedStyle(element).userSelect !== "none";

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
