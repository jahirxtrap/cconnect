import { SvelteMap } from "svelte/reactivity";
import { COMPANION_SCOPE, windowScope } from "./appWindow";

export const STORAGE_PREFIX = "cconnect.";

const MISSING = Symbol("missing");

const parse = (raw: string | null): unknown => {
  if (raw === null) return undefined;
  try {
    return JSON.parse(raw);
  } catch {
    return undefined;
  }
};

const raws = new Map<string, string | null>();
const values = new SvelteMap<string, unknown>();

const remember = (name: string, raw: string | null) => {
  if (raws.has(name) && raws.get(name) === raw) return;
  raws.set(name, raw);
  const value = parse(raw);
  values.set(name, value === undefined ? MISSING : value);
};

const claim = (name: string) => {
  if (raws.has(name)) return;
  queueMicrotask(() => remember(name, localStorage.getItem(STORAGE_PREFIX + name)));
};

for (let index = 0; index < localStorage.length; index++) {
  const name = localStorage.key(index);
  if (name?.startsWith(STORAGE_PREFIX)) remember(name.slice(STORAGE_PREFIX.length), localStorage.getItem(name));
}

window.addEventListener("storage", (event) => {
  if (event.storageArea !== localStorage) return;
  if (event.key === null) {
    for (const name of [...raws.keys()]) remember(name, localStorage.getItem(STORAGE_PREFIX + name));
  } else if (event.key.startsWith(STORAGE_PREFIX)) remember(event.key.slice(STORAGE_PREFIX.length), event.newValue);
});

class Store {
  readonly #scope: string;

  constructor(scope: string) {
    this.#scope = scope;
  }

  get<T>(key: string, fallback: T): T {
    const name = this.#scope + key;
    claim(name);
    const value = values.get(name);
    return value === undefined || value === MISSING ? fallback : (value as T);
  }

  set<T>(key: string, value: T) {
    const name = this.#scope + key;
    const raw = JSON.stringify(value);
    localStorage.setItem(STORAGE_PREFIX + name, raw);
    remember(name, raw);
  }

  remove(key: string) {
    const name = this.#scope + key;
    localStorage.removeItem(STORAGE_PREFIX + name);
    remember(name, null);
  }
}

export const store = new Store("");

export const windowStore = new Store(windowScope);

export const companionStore = new Store(COMPANION_SCOPE);
