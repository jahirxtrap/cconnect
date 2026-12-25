import type { PagePlace } from "$lib/platform/androidPdf";
import type { FindResult } from "$lib/ui/FindBar.svelte";
import { lastFind } from "$lib/ui/lastFind";
import { zoomStep } from "$lib/ui/zoomLevels";

export interface DocumentHandle {
  find: (query: string) => Promise<number>;
  step: (forward: boolean) => Promise<number>;
  clearFind: () => void;
  resize: (scale: number) => void;
  fit: () => void;
}

export interface DocumentSheet {
  name: string;
  index: number;
}

/** What the preview's bar knows of the document on show: where it is, its index, search and size. */
export class DocumentTools {
  finding = $state(false);
  request = $state(0);
  query = $state("");
  found = $state<FindResult | null>(null);
  scale = $state(1);
  home = $state(1);
  place = $state.raw<PagePlace | null>(null);
  progress = $state<number | null>(null);
  contents = $state.raw<(() => void) | null>(null);
  sheets = $state.raw<DocumentSheet[]>([]);
  #handle = $state.raw<DocumentHandle | null>(null);
  #search = 0;

  get ready(): boolean {
    return this.#handle !== null;
  }

  attach(handle: DocumentHandle) {
    this.#handle = handle;
    if (this.finding) void this.edit(this.query);
    return () => {
      if (this.#handle === handle) this.#handle = null;
    };
  }

  show() {
    if (!this.finding) this.query = lastFind.query;
    this.finding = true;
    this.request++;
  }

  close() {
    this.finding = false;
    this.found = null;
    this.#search++;
    this.#handle?.clearFind();
  }

  async edit(value: string) {
    this.query = lastFind.query = value;
    const search = ++this.#search;
    const handle = this.#handle;
    if (!handle || !value) {
      handle?.clearFind();
      this.found = null;
      return;
    }
    const count = await handle.find(value);
    if (search !== this.#search) return;
    const index = count ? await handle.step(true) : -1;
    if (search === this.#search) this.found = { index, count };
  }

  async step(forward: boolean) {
    if (!this.found) {
      await this.edit(this.query);
      return;
    }
    const search = this.#search;
    const index = await this.#handle?.step(forward);
    if (index !== undefined && search === this.#search) this.found = { ...this.found, index };
  }

  zoom(direction: number) {
    const next = zoomStep(this.scale, direction);
    if (next !== undefined) this.#handle?.resize(next);
  }

  fit() {
    this.#handle?.fit();
  }
}
