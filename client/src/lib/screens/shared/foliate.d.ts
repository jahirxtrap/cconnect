declare module "foliate-js/view.js" {
  export interface BookEntry {
    label?: string;
    href?: string;
    subitems?: BookEntry[] | null;
  }

  export interface BookSection {
    load: () => Promise<string | null | undefined> | string | null | undefined;
    unload?: () => void;
    pageSpread?: "left" | "right" | "center";
  }

  export interface Book {
    sections: BookSection[];
    toc?: BookEntry[] | null;
    dir?: string;
    destroy?: () => void;
  }

  export interface BookLocation {
    fraction?: number;
    cfi: string;
    tocItem?: BookEntry | null;
  }

  export interface BookRenderer extends HTMLElement {
    setStyles?: (css: string) => void;
    getContents: () => { doc: Document | null }[];
  }

  export interface BookHits {
    subitems?: { cfi: string }[];
  }

  export interface View extends HTMLElement {
    renderer: BookRenderer;
    isFixedLayout: boolean;
    lastLocation: BookLocation | null;
    open: (book: Book) => Promise<void>;
    init: (options: { lastLocation?: string | null }) => Promise<void>;
    close: () => void;
    goTo: (target: string) => Promise<unknown>;
    goToFraction: (fraction: number) => Promise<void>;
    select: (target: string) => Promise<void>;
    deselect: () => void;
    prev: () => Promise<void>;
    next: () => Promise<void>;
    goLeft: () => Promise<void>;
    goRight: () => Promise<void>;
    search: (options: { query: string }) => AsyncGenerator<BookHits | "done">;
    clearSearch: () => void;
  }

  export const makeBook: (file: File) => Promise<Book>;
}

declare module "foliate-js/epubcfi.js" {
  export const compare: (one: string, other: string) => number;
}
