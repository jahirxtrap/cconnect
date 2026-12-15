import { matchesLabel } from "$lib/data/textMatch";
import { t } from "$lib/i18n/index.svelte";
import { plainLines } from "$lib/markdown/render";
import { store } from "$lib/platform/storage";

export type NotesView = "cards" | "list";

export interface Note {
  id: string;
  body: string;
  title?: string;
  updatedAt: number;
  deletedAt?: number;
  draft?: boolean;
}

interface History {
  past: string[];
  future: string[];
  at: number;
}

const ITEMS_KEY = "notes.items";
const VIEW_KEY = "notes.view";
const LEGACY_KEY = "notes.scratch";
const SAVE_DELAY_MS = 400;
const TITLE_LIMIT = 40;
const ELLIPSIS = "…";
const HISTORY_GAP_MS = 800;
const HISTORY_LIMIT = 200;

const clipped = (line: string): string => {
  const glyphs = [...line];
  if (glyphs.length <= TITLE_LIMIT) return line;
  const cut = glyphs.slice(0, TITLE_LIMIT - 1).join("");
  const space = cut.lastIndexOf(" ");
  return `${(space > 0 ? cut.slice(0, space) : cut).trimEnd()}${ELLIPSIS}`;
};

const autoTitle = (body: string): string => clipped(plainLines(body)[0] ?? "");

export const noteTitle = (note: Note): string => note.title || autoTitle(note.body);

export const noteLabel = (note: Note): string => noteTitle(note) || t("NOTE_UNTITLED");

export const notePreview = (body: string): string => plainLines(body).slice(1).join(" ");

const restored = (): Note[] => {
  const saved = store.get<Note[] | null>(ITEMS_KEY, null);
  if (saved) return saved;
  const legacy = store.get(LEGACY_KEY, "");
  return legacy.trim() ? [{ id: crypto.randomUUID(), body: legacy, updatedAt: Date.now() }] : [];
};

class Notes {
  #pending = $state<Note[] | null>(null);
  readonly #stored = $derived(restored());
  readonly view = $derived(store.get<NotesView>(VIEW_KEY, "cards"));
  readonly cards = $derived(this.view === "cards");
  formatted = $state(false);
  searching = $state(false);
  query = $state("");
  history = $state<Record<string, History>>({});

  #timer: ReturnType<typeof setTimeout> | null = null;

  get items(): Note[] {
    return this.#pending ?? this.#stored;
  }

  set items(next: Note[]) {
    this.#pending = next;
  }

  readonly listed = $derived.by(() => {
    const needle = this.searching ? this.query.trim() : "";
    return this.items
      .filter((note) => !note.deletedAt)
      .filter((note) => !needle || matchesLabel(`${note.title ?? ""}\n${note.body}`, needle))
      .sort((left, right) => right.updatedAt - left.updatedAt);
  });

  search(on: boolean) {
    this.searching = on;
    if (!on) this.query = "";
  }

  find(id: string): Note | null {
    return this.items.find((note) => note.id === id && !note.deletedAt) ?? null;
  }

  create(): string {
    const note: Note = { id: crypto.randomUUID(), body: "", updatedAt: Date.now(), draft: true };
    this.items = [...this.items, note];
    return note.id;
  }

  rename(id: string, title: string) {
    const named = title.trim();
    this.items = this.items.map((note) =>
      note.id === id
        ? {
            ...note,
            title: named && named !== autoTitle(note.body) ? named : undefined,
            updatedAt: Date.now(),
            draft: note.draft && !named ? true : undefined,
          }
        : note,
    );
    this.#save();
  }

  duplicate(id: string): string | null {
    const note = this.find(id);
    if (!note) return null;
    const copy: Note = { id: crypto.randomUUID(), body: note.body, title: note.title, updatedAt: Date.now() };
    this.items = [...this.items, copy];
    this.#save();
    return copy.id;
  }

  write(id: string, body: string) {
    this.#change(id, body, true);
  }

  apply(id: string, body: string) {
    this.#change(id, body, false);
  }

  #change(id: string, body: string, coalesce: boolean) {
    const current = this.find(id);
    if (!current || current.body === body) return;
    this.#record(id, current.body, coalesce);
    this.#set(id, body);
  }

  undo(id: string) {
    const entry = this.history[id];
    const note = this.find(id);
    if (!entry?.past.length || !note) return;
    this.history[id] = {
      past: entry.past.slice(0, -1),
      future: [...entry.future, note.body],
      at: 0,
    };
    this.#set(id, entry.past[entry.past.length - 1]);
  }

  redo(id: string) {
    const entry = this.history[id];
    const note = this.find(id);
    if (!entry?.future.length || !note) return;
    this.history[id] = {
      past: [...entry.past, note.body],
      future: entry.future.slice(0, -1),
      at: 0,
    };
    this.#set(id, entry.future[entry.future.length - 1]);
  }

  #record(id: string, previous: string, coalesce: boolean) {
    const entry = this.history[id] ?? { past: [], future: [], at: 0 };
    const now = Date.now();
    const apart = !coalesce || now - entry.at > HISTORY_GAP_MS;
    const past = apart ? [...entry.past, previous].slice(-HISTORY_LIMIT) : entry.past;
    this.history[id] = { past, future: [], at: coalesce ? now : 0 };
  }

  #set(id: string, body: string) {
    this.items = this.items.map((note) =>
      note.id === id
        ? { ...note, body, updatedAt: Date.now(), draft: note.draft && !body.trim() ? true : undefined }
        : note,
    );
    this.#schedule();
  }

  remove(id: string) {
    this.items = this.items.map((note) =>
      note.id === id ? { ...note, body: "", updatedAt: Date.now(), deletedAt: Date.now() } : note,
    );
    this.#save();
  }

  restore(note: Note) {
    const restored = { ...note, updatedAt: Date.now() };
    this.items = this.items.some((item) => item.id === note.id)
      ? this.items.map((item) => (item.id === note.id ? restored : item))
      : [...this.items, restored];
    this.#save();
  }

  discardEmpty(id: string) {
    const note = this.find(id);
    if (!note?.draft || note.body.trim() || note.title) return;
    this.items = this.items.filter((item) => item.id !== id);
    this.#save();
  }

  replaceAll(items: Note[]) {
    this.items = items;
    this.history = {};
    this.#save();
  }

  show(view: NotesView) {
    store.set(VIEW_KEY, view);
  }

  #schedule() {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = setTimeout(() => this.#save(), SAVE_DELAY_MS);
  }

  #save() {
    if (this.#timer !== null) clearTimeout(this.#timer);
    this.#timer = null;
    store.set(ITEMS_KEY, this.items);
    store.remove(LEGACY_KEY);
    this.#pending = null;
  }
}

export const notes = new Notes();
