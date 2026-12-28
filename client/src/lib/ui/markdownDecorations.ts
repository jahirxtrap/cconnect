import { fromAction } from "svelte/attachments";
import { t } from "$lib/i18n/index.svelte";
import { SOURCE, SOURCE_SET } from "$lib/markdown/githubHtml";
import { holdImage } from "$lib/services/mediaSource";
import { inlineIcon } from "./inlineIcon";
import { linkOwner } from "./linkOwner";
import { markTemplates } from "./markdownIcons";
import { hscrollbar } from "./scrollbar";

export interface LinkIcon {
  icon: Element;
  leads: boolean;
}

export interface Decorations {
  dark: boolean;
  linkIcon: (url: string) => LinkIcon | null;
  imageUrl: (source: string) => string | null;
}

interface Picture {
  url: string | null;
  held: { destroy: () => void };
}

const addBar = hscrollbar({ touchIndicator: true });

const ALERT_KINDS = ["note", "tip", "important", "warning", "caution"];
const COLOR_SCHEME = /\(\s*prefers-color-scheme\s*:\s*(dark|light)\s*\)/gi;
const ALWAYS = "(min-width: 0)";
const NEVER = "(max-width: 0)";
const ONE_THEME = /#gh-(dark|light)-mode-only$/;
const FIRST_SOURCE = /^\s*(\S+)/;
const MISSING_CLASS = "md-missing";
const HIDDEN_CLASS = "md-hidden";

const decorate = (node: HTMLElement, options: Decorations) => {
  const bars = new Map<HTMLElement, ReturnType<typeof addBar>>();
  const pictures = new Map<HTMLImageElement, Picture>();

  const prune = <T extends Element, H>(held: Map<T, H>, drop: (value: H) => void) => {
    for (const [element, value] of held) {
      if (element.isConnected) continue;
      drop(value);
      held.delete(element);
    }
  };

  const fits = (media: string) =>
    window.matchMedia(media.replace(COLOR_SCHEME, (_, scheme: string) => ((scheme.toLowerCase() === "dark") === options.dark ? ALWAYS : NEVER))).matches;

  const sourceOf = (image: HTMLImageElement): string => {
    const own = image.getAttribute(SOURCE) ?? "";
    const choices = [...(image.closest("picture")?.querySelectorAll("source") ?? [])];
    const chosen = choices.find((source) => !source.media || fits(source.media))?.getAttribute(SOURCE_SET);
    return FIRST_SOURCE.exec(chosen ?? "")?.[1] ?? own;
  };

  const noteOf = (image: HTMLImageElement) => {
    const next = image.nextElementSibling;
    return next?.classList.contains(MISSING_CLASS) ? next : null;
  };

  const showMissing = (image: HTMLImageElement, missing: boolean) => {
    image.classList.toggle(HIDDEN_CLASS, missing);
    if (!missing) {
      noteOf(image)?.remove();
      return;
    }
    if (noteOf(image)) return;
    const note = document.createElement("span");
    note.className = MISSING_CLASS;
    note.textContent = image.alt || (image.getAttribute(SOURCE) ?? "");
    image.after(note);
  };

  const place = (image: HTMLImageElement) => {
    const source = sourceOf(image);
    const theme = ONE_THEME.exec(source)?.[1];
    if (theme && (theme === "dark") !== options.dark) {
      noteOf(image)?.remove();
      image.classList.add(HIDDEN_CLASS);
      return;
    }
    const url = options.imageUrl(source.replace(ONE_THEME, ""));
    const picture = pictures.get(image);
    if (picture?.url === url) {
      image.classList.toggle(HIDDEN_CLASS, noteOf(image) !== null);
      return;
    }
    if (url === null) {
      showMissing(image, true);
      return;
    }
    if (picture) picture.held.destroy();
    const held = holdImage(image, { url, onload: () => showMissing(image, false), onerror: () => showMissing(image, true) });
    pictures.set(image, { url, held });
  };

  const titled = (quote: HTMLElement) => {
    if (quote.dataset.decorated) return;
    quote.dataset.decorated = "true";
    const kind = quote.dataset.alert ?? ALERT_KINDS[0];
    const title = document.createElement("p");
    title.className = "md-alert-title";
    title.append(markTemplates().alerts[ALERT_KINDS.indexOf(kind)].cloneNode(true), t(`ALERT_${kind.toUpperCase()}`));
    quote.prepend(title);
  };

  const linked = (anchor: HTMLAnchorElement) => {
    if (anchor.dataset.decorated || linkOwner(anchor) !== node) return;
    anchor.dataset.decorated = "true";
    anchor.dataset.press = "off";
    const found = anchor.textContent?.trim() ? options.linkIcon(anchor.getAttribute("href") ?? "") : null;
    if (!found) return;
    const icon = inlineIcon(found.icon, found.leads);
    if (found.leads) anchor.prepend(icon);
    else anchor.append(icon);
  };

  const apply = (root: Element) => {
    const within = <T extends Element>(selector: string): T[] => [
      ...(root.matches(selector) ? [root as T] : []),
      ...root.querySelectorAll<T>(selector),
    ];
    for (const scroller of within<HTMLElement>("table, pre")) {
      if (!bars.has(scroller)) bars.set(scroller, addBar(scroller));
    }
    within<HTMLImageElement>(`img[${SOURCE}]`).forEach(place);
    within<HTMLElement>("blockquote.md-alert").forEach(titled);
    within<HTMLAnchorElement>("a").forEach(linked);
  };

  apply(node);
  const observer = new MutationObserver((records) => {
    if (records.some((record) => record.removedNodes.length)) {
      prune(bars, (removeBar) => removeBar?.());
      prune(pictures, ({ held }) => held.destroy());
    }
    for (const record of records) {
      for (const added of record.addedNodes) if (added instanceof Element) apply(added);
    }
  });
  observer.observe(node, { childList: true, subtree: true });

  return {
    update(next: Decorations) {
      const recolored = next.dark !== options.dark;
      options = next;
      if (recolored) node.querySelectorAll<HTMLImageElement>(`img[${SOURCE}]`).forEach(place);
    },
    destroy() {
      observer.disconnect();
      bars.forEach((removeBar) => removeBar?.());
      pictures.forEach(({ held }) => held.destroy());
    },
  };
};

/** Adds to HTML made from Markdown its link icons, alert titles, images and scrollbars. */
export const decorated = (options: () => Decorations) => fromAction(decorate, options);
