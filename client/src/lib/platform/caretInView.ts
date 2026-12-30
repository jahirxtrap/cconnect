const MIRRORED = [
  "boxSizing", "width", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
  "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth",
  "fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing", "lineHeight",
  "textTransform", "textIndent", "whiteSpace", "wordSpacing", "overflowWrap", "tabSize",
] as const;

const TEXT_METRICS = new Set<string>(["fontSize", "lineHeight", "letterSpacing", "wordSpacing", "textIndent"]);

const inRem = (value: string, root: number): string => (value.endsWith("px") ? `${parseFloat(value) / root}rem` : value);

const caretTop = (node: HTMLTextAreaElement, style: CSSStyleDeclaration): number => {
  const root = parseFloat(getComputedStyle(document.documentElement).fontSize);
  const mirror = document.createElement("div");
  for (const property of MIRRORED) {
    mirror.style[property] = TEXT_METRICS.has(property) ? inRem(style[property], root) : style[property];
  }
  mirror.style.cssText += ";position:absolute;visibility:hidden;top:0;left:-9999px;height:auto;white-space:pre-wrap";
  const marker = document.createElement("span");
  mirror.textContent = node.value.slice(0, node.selectionEnd);
  marker.textContent = node.value.slice(node.selectionEnd) || ".";
  mirror.append(marker);
  document.body.append(mirror);
  const top = marker.offsetTop;
  mirror.remove();
  return top;
};

export const revealCaret = (node: HTMLTextAreaElement) => {
  if (node.scrollHeight <= node.clientHeight) return;
  const style = getComputedStyle(node);
  const line = parseFloat(style.lineHeight);
  const top = caretTop(node, style);
  if (top < node.scrollTop) node.scrollTop = top;
  else if (top + line > node.scrollTop + node.clientHeight) node.scrollTop = top + line - node.clientHeight;
};

const leapt = (event: Event): boolean =>
  event instanceof InputEvent &&
  !event.isComposing &&
  (event.inputType.startsWith("history") || (event.data?.length ?? 0) > 1);

export const followCaretLeaps = () =>
  document.addEventListener("input", (event) => {
    if (event.target instanceof HTMLTextAreaElement && leapt(event)) revealCaret(event.target);
  });
