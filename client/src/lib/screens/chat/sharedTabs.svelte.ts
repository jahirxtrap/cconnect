import { untrack } from "svelte";

interface Shape<T, S> {
  read: () => string;
  write: (raw: string) => void;
  prefix: string;
  open: (stored: S, id: string) => T;
  keep: (tab: T) => S;
  blank?: () => T[];
}

const storedIn = <S>(raw: string): S[] => {
  try {
    return (JSON.parse(raw || "{}") as { tabs?: S[] }).tabs ?? [];
  } catch {
    return [];
  }
};

/** The tabs every window of the app shares through the store, where an edit waits until it is saved. */
export class SharedTabs<T extends { id: string }, S extends { id?: string }> {
  readonly #shape: Shape<T, S>;
  #written: string;
  #known: T[] = [];
  #parsed = new Map<string, { text: string; tab: T }>();
  #pending = $state.raw<T[] | null>(null);

  readonly #stored = $derived.by(() => {
    const raw = this.#shape.read();
    return untrack(() => this.#parse(raw));
  });

  constructor(shape: Shape<T, S>) {
    this.#shape = shape;
    this.#written = shape.read();
  }

  get list(): T[] {
    return this.#pending ?? this.#stored;
  }

  set list(tabs: T[]) {
    this.#pending = tabs;
  }

  save() {
    if (!this.#pending) return;
    const raw = JSON.stringify({ tabs: this.#pending.map(this.#shape.keep) });
    if (this.#shape.read() === this.#written) this.#written = raw;
    this.#shape.write(raw);
    this.#pending = null;
    this.#known = untrack(() => this.list);
  }

  follow(onChange: (before: T[]) => void) {
    this.#known = untrack(() => this.list);
    $effect(() => {
      const raw = this.#shape.read();
      if (raw === this.#written) return;
      this.#written = raw;
      untrack(() => {
        const before = this.#known;
        this.#known = this.list;
        onChange(before);
      });
    });
  }

  #parse(raw: string): T[] {
    const parsed = new Map<string, { text: string; tab: T }>();
    const tabs = storedIn<S>(raw).map((stored, index) => {
      const id = stored.id ?? `${this.#shape.prefix}${index}`;
      const text = JSON.stringify(stored);
      const known = this.#parsed.get(id);
      const tab = known?.text === text ? known.tab : this.#shape.open(stored, id);
      parsed.set(id, { text, tab });
      return tab;
    });
    this.#parsed = parsed;
    return tabs.length ? tabs : (this.#shape.blank?.() ?? []);
  }
}
