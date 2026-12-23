const TITLED = "[title]";

const held = new Map<Element, string>();

const giveBack = (under: Element | null) => {
  for (const [element, title] of held) {
    if (under && element.contains(under)) continue;
    held.delete(element);
    if (!element.hasAttribute("title")) element.setAttribute("title", title);
  }
};

const take = (under: Element) => {
  for (let element = under.closest(TITLED); element; element = element.closest(TITLED)) {
    held.set(element, element.getAttribute("title") ?? "");
    element.removeAttribute("title");
  }
};

/** Takes the title off what the mouse is over, so the system never draws it, and gives it back after. */
export const silenceNativeTips = () => {
  const over = (event: PointerEvent) => {
    if (event.pointerType === "touch") return;
    const under = event.target instanceof Element ? event.target : null;
    giveBack(under);
    if (under) take(under);
  };
  window.addEventListener("pointermove", over, { capture: true, passive: true });
  document.documentElement.addEventListener("pointerleave", () => giveBack(null));
};
