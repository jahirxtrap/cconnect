export const EDITABLE = "input, textarea, [contenteditable]";

export const SELECTABLE = `${EDITABLE}, .selectable`;

export const matches = (target: EventTarget | null, selector: string) =>
  target instanceof Element && target.closest(selector) !== null;

export const selectableRoot = (node: Node | null) => {
  const host = node instanceof Element ? node : node?.parentElement;
  return host?.closest(SELECTABLE) ?? null;
};

export const selectContents = (node: Node) => {
  const range = document.createRange();
  range.selectNodeContents(node);
  const selection = document.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
};
