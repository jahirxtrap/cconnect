import type { Book, BookEntry, BookLocation, View } from "foliate-js/view.js";
import { openExternal } from "$lib/platform";
import { EXTERNAL_LINK } from "$lib/ui/webLink";
import { sealedPage } from "./bookPage";
import type { DocumentHandle } from "./documentTools.svelte";

export interface Chapter {
  label: string;
  href: string;
  depth: number;
}

export interface BookSpot {
  fraction: number;
  cfi: string;
  chapter: string | null;
}

export interface BookLook {
  dark: boolean;
  scheme: string;
  ink: string;
  link: string;
}

export interface BookOptions {
  place: string | null;
  scale: number;
  look: BookLook;
  onmove: (spot: BookSpot) => void;
  onscale: (scale: number) => void;
  onkey: (event: KeyboardEvent) => void;
}

const TURNS = {
  left: (view: View) => view.goLeft(),
  right: (view: View) => view.goRight(),
  next: (view: View) => view.next(),
  previous: (view: View) => view.prev(),
};

export type PageTurn = keyof typeof TURNS;

export interface OpenedBook extends DocumentHandle {
  chapters: Chapter[];
  dress: (look: BookLook) => void;
  goTo: (href: string) => void;
  seek: (fraction: number) => void;
  turn: (way: PageTurn) => void;
  close: () => void;
}

const LAYOUT = { margin: "36px", gap: "6%", "max-inline-size": "680px", animated: "" };
const FIT = "fit-page";

const seal = (book: Book) => {
  for (const section of book.sections) {
    const load = section.load.bind(section);
    const unload = section.unload?.bind(section);
    let page: string | null = null;
    section.load = async () => {
      const url = page ? null : await load();
      if (url) page = await sealedPage(url);
      return page;
    };
    section.unload = () => {
      if (page) URL.revokeObjectURL(page);
      page = null;
      unload?.();
    };
  }
};

const chaptersOf = (entries: BookEntry[] | null | undefined, depth = 0): Chapter[] =>
  (entries ?? []).flatMap(({ label, href, subitems }) => [
    ...(href ? [{ label: label?.trim() || href, href, depth }] : []),
    ...chaptersOf(subitems, depth + 1),
  ]);

const spotOf = ({ fraction, cfi, tocItem }: BookLocation): BookSpot => ({
  fraction: fraction ?? 0,
  cfi,
  chapter: tocItem?.label?.trim() || null,
});

const styleOf = ({ dark, scheme, ink, link }: BookLook, scale: number) => `
  html { color-scheme: ${scheme}; font-size: ${scale * 100}% !important; color: ${ink}; background: none !important; }
  body { background: none !important; }
  a:any-link { color: ${link}; }
  ${
    dark
      ? `body, body *:not(a, a *) { color: ${ink} !important; }
         body * { background-color: transparent !important; border-color: currentColor !important; }`
      : ""
  }
`;

export const openBook = async (host: HTMLElement, file: File, options: BookOptions): Promise<OpenedBook> => {
  const [{ makeBook }, { compare }] = await Promise.all([import("foliate-js/view.js"), import("foliate-js/epubcfi.js")]);
  const book = await makeBook(file);
  if (book.sections[0]) book.sections[0].pageSpread ??= "center";
  seal(book);
  const view = document.createElement("foliate-view") as View;
  view.style.cssText = "display: block; position: absolute; inset: 0";
  host.append(view);

  let { look, scale } = options;
  let hits: string[] = [];
  let hit = -1;
  let searches = 0;

  const dress = () => view.renderer.setStyles?.(styleOf(look, scale));

  const resize = (next: number) => {
    scale = next;
    if (view.isFixedLayout) view.renderer.setAttribute("zoom", scale === 1 ? FIT : `${scale}`);
    else dress();
    options.onscale(scale);
  };

  const passWheel = (event: WheelEvent) => {
    const { ctrlKey, deltaX, deltaY } = event;
    const passed = new WheelEvent("wheel", { bubbles: true, cancelable: true, ctrlKey, deltaX, deltaY });
    if (!host.dispatchEvent(passed)) event.preventDefault();
  };

  view.addEventListener("relocate", (event) => options.onmove(spotOf((event as CustomEvent<BookLocation>).detail)));
  view.addEventListener("external-link", (event) => {
    event.preventDefault();
    const { href } = (event as CustomEvent<{ href: string }>).detail;
    if (EXTERNAL_LINK.test(href)) openExternal(href);
  });
  view.addEventListener("load", (event) => {
    const { doc } = (event as CustomEvent<{ doc: Document }>).detail;
    doc.addEventListener("keydown", options.onkey);
    doc.addEventListener("wheel", passWheel, { passive: false });
  });

  const close = () => {
    view.close();
    view.remove();
    for (const section of book.sections) section.unload?.();
    book.destroy?.();
  };

  try {
    await view.open(book);
    for (const [name, value] of Object.entries(LAYOUT)) view.renderer.setAttribute(name, value);
    resize(view.isFixedLayout ? 1 : scale);
    await view.init({ lastLocation: options.place });
  } catch (error) {
    close();
    throw error;
  }

  return {
    chapters: chaptersOf(book.toc),
    dress: (next) => {
      look = next;
      if (!view.isFixedLayout) dress();
    },
    goTo: (href) => void view.goTo(href),
    seek: (fraction) => void view.goToFraction(fraction),
    turn: (way) => void TURNS[way](view),
    find: async (query) => {
      const search = ++searches;
      const from = view.lastLocation?.cfi;
      const found: string[] = [];
      view.clearSearch();
      for await (const step of view.search({ query })) {
        if (search !== searches) return 0;
        if (step !== "done" && step.subitems) found.push(...step.subitems.map(({ cfi }) => cfi));
      }
      hits = found;
      hit = (from ? found.findIndex((cfi) => compare(cfi, from) >= 0) : 0) - 1;
      return hits.length;
    },
    step: async (forward) => {
      if (!hits.length) return -1;
      hit = (hit + (forward ? 1 : -1) + hits.length) % hits.length;
      await view.select(hits[hit]);
      return hit;
    },
    clearFind: () => {
      searches++;
      hits = [];
      hit = -1;
      view.clearSearch();
      view.deselect();
    },
    resize,
    fit: () => resize(1),
    close,
  };
};
