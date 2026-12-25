import { ICON_GLUE, ICON_SPACE } from "$lib/platform/selection";

export const ICON_MARK_CLASS = "icon-mark";

export const inlineIconClass = (leads: boolean) => (leads ? "inline-icon" : "inline-icon inline-icon-after");

/** An icon inside a line of text, marked with it by the selection and left out of what is copied. */
export const inlineIcon = (icon: Element, leads: boolean): HTMLElement => {
  const mark = document.createElement("span");
  mark.className = ICON_MARK_CLASS;
  mark.setAttribute("aria-hidden", "true");
  const holder = document.createElement("span");
  holder.className = inlineIconClass(leads);
  holder.append(ICON_SPACE, icon.cloneNode(true));
  mark.append(...(leads ? [holder, ICON_GLUE] : [ICON_GLUE, holder]));
  return mark;
};
