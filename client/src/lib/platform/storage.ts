import { SvelteMap } from "svelte/reactivity";
import { windowScope } from "./appWindow";

export const STORAGE_PREFIX = "cconnect.";

const parse = (raw: string | null): unknown => {
  if (raw === null) return undefined;
  try {
    return JSON.parse(raw);
  } catch {
    return undefined;
  }
};

const values = new SvelteMap<string, unknown>();

const remember = (name: string, raw: string | null) => {
  const value = parse(raw);
  if (value === undefined) values.delete(name);
  else values.set(name, value);
};

const load = () => {
  values.clear();
  for (let index = 0; index < localStorage.length; index++) {
    const name = localStorage.key(index);
    if (name?.startsWith(STORAGE_PREFIX)) remember(name.slice(STORAGE_PREFIX.length), localStorage.getItem(name));
  }
};

load();

window.addEventListener("storage", (event) => {
  if (event.storageArea !== localStorage) return;
  if (event.key === null) load();
  else if (event.key.startsWith(STORAGE_PREFIX)) remember(event.key.slice(STORAGE_PREFIX.length), event.newValue);
});

class Store {
  readonly #scope: string;

  constructor(scope: string) {
    this.#scope = scope;
  }

  get<T>(key: string, fallback: T): T {
    const value = values.get(this.#scope + key);
    return value === undefined ? fallback : (value as T);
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
    values.delete(name);
  }
}

export const store = new Store("");

export const windowStore = new Store(windowScope);
