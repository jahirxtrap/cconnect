import type { Snippet } from "svelte";
import { keepUnchanged } from "$lib/data/stableList";
import { t } from "$lib/i18n/index.svelte";
import type { Outcome } from "$lib/services/http";
import { downloadUrl, sharedApi, type FileApi, type SharedEntry, type TempHolder } from "$lib/services/sharedApi";
import { SharedWatch } from "$lib/services/sharedWatch.svelte";
import { sharedUploads, type UploadTarget } from "$lib/services/uploadApi";
import type { IconSource } from "$lib/ui/icons";

export interface FileWatch {
  readonly entries: SharedEntry[] | null;
  readonly refused?: string | null;
  readonly role: string;
  readonly holder: TempHolder | null;
  connect(): void;
  close(): void;
  watch(path: string): void;
  refresh(): void | Promise<void>;
}

export interface FileOutage {
  icon: IconSource;
  text: string;
  detail: string;
}

export interface FilePlace {
  path: string;
  failure: string | null;
  readonly key: string;
}

let places = 0;

export const placeKey = () => `place|${++places}`;

export interface FileStore {
  readonly id: string;
  readonly title: string;
  readonly watch: FileWatch;
  readonly place?: FilePlace;
  readonly api: FileApi;
  readonly uploads: UploadTarget;
  readonly shared: boolean;
  readonly root?: string;
  readonly rootIcon?: IconSource;
  readonly lobby?: Snippet<[open: (path: string) => void]>;
  readonly lobbyOptions?: Snippet;
  urlOf(path: string): string;
  nameOf?(path: string): string | undefined;
  lost?(path: string): boolean;
  toShared?: (path: string) => Promise<string | null>;
  outage?: () => FileOutage | null;
  onBack?: () => void;
}

type Listing = (path: string) => Promise<Outcome<SharedEntry[], unknown>>;

export class ListedWatch implements FileWatch {
  entries = $state.raw<SharedEntry[] | null>(null);
  refused = $state<string | null>(null);
  readonly role = "";
  readonly holder = null;

  #list: Listing;
  #words: (failure: unknown) => string;
  #lobby: (() => Promise<void>) | null;
  #path = "";
  #asked = 0;
  #listed = new Map<string, SharedEntry[]>();

  constructor(list: Listing, words: (failure: unknown) => string, lobby: (() => Promise<void>) | null = null) {
    this.#list = list;
    this.#words = words;
    this.#lobby = lobby;
  }

  get #inLobby() {
    return !this.#path && this.#lobby !== null;
  }

  connect() {}

  close() {}

  watch(path: string) {
    this.#path = path;
    const known = this.#inLobby ? [] : this.#listed.get(path);
    this.refused = null;
    this.entries = known ?? null;
    if (this.#inLobby) void this.#lobby?.();
    else if (!known) void this.#load();
  }

  async refresh() {
    this.#listed.clear();
    await Promise.all([this.#lobby?.(), this.#inLobby || this.#load()]);
  }

  async #load() {
    const asked = ++this.#asked;
    const path = this.#path;
    const found = await this.#list(path);
    if (found.ok) {
      this.#listed.set(path, found.value);
    } else {
      this.#listed.clear();
      await this.#lobby?.();
    }
    if (asked !== this.#asked || path !== this.#path) return;
    this.refused = found.ok ? null : this.#words(found.failure);
    this.entries = keepUnchanged(this.entries, found.value ?? [], (entry) => entry.name);
  }
}

export const sharedStore = (): FileStore => ({
  id: "shared",
  get title() {
    return t("SHARED");
  },
  watch: new SharedWatch(),
  api: sharedApi,
  get uploads() {
    return sharedUploads();
  },
  shared: true,
  urlOf: (path) => downloadUrl(path),
});
