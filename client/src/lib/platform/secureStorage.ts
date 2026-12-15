import { SvelteMap } from "svelte/reactivity";
import { isTauri } from "./index";
import { store, STORAGE_PREFIX } from "./storage";

const PREFIX = "enc:v1:";

class SecureStore {
  #values = new SvelteMap<string, unknown>();
  #available = false;
  #keys = new Set<string>();
  #turns = new Map<string, number>();

  async load(keys: string[]) {
    for (const key of keys) this.#keys.add(key);
    if (isTauri) {
      const { invoke } = await import("@tauri-apps/api/core");
      this.#available = await invoke<boolean>("secret_available").catch(() => false);
    }
    for (const key of keys) {
      const raw = store.get<unknown>(key, null);
      this.#values.set(key, await this.#open(raw));
      if (this.#available && raw !== null && !this.#sealed(raw)) void this.#persist(key, raw);
    }
    window.addEventListener("storage", (event) => {
      const key = event.key?.startsWith(STORAGE_PREFIX) ? event.key.slice(STORAGE_PREFIX.length) : null;
      if (key && this.#keys.has(key)) void this.#follow(key, event.newValue);
    });
  }

  get<T>(key: string, fallback: T): T {
    const value = this.#values.get(key);
    return value === undefined || value === null ? fallback : (value as T);
  }

  set<T>(key: string, value: T) {
    this.#values.set(key, value);
    void this.#persist(key, value);
  }

  async #follow(key: string, raw: string | null) {
    const turn = (this.#turns.get(key) ?? 0) + 1;
    this.#turns.set(key, turn);
    const value = await this.#open(raw === null ? null : this.#parse(raw));
    if (this.#turns.get(key) === turn) this.#values.set(key, value);
  }

  #sealed(raw: unknown): raw is string {
    return typeof raw === "string" && raw.startsWith(PREFIX);
  }

  async #open(raw: unknown): Promise<unknown> {
    if (!this.#sealed(raw)) return raw;
    if (!isTauri) return null;
    const { invoke } = await import("@tauri-apps/api/core");
    const plain = await invoke<string | null>("secret_unprotect", { value: raw.slice(PREFIX.length) }).catch(() => null);
    return plain === null ? null : this.#parse(plain);
  }

  async #persist(key: string, value: unknown) {
    if (!this.#available) {
      store.set(key, value);
      return;
    }
    const { invoke } = await import("@tauri-apps/api/core");
    const sealed = await invoke<string | null>("secret_protect", { value: JSON.stringify(value) }).catch(() => null);
    if (sealed === null) store.set(key, value);
    else store.set(key, `${PREFIX}${sealed}`);
  }

  #parse(raw: string): unknown {
    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  }
}

export const secureStore = new SecureStore();

export const SECURE_KEYS = ["environments", "ssh.profiles", "security.keys", "drive.session"];
