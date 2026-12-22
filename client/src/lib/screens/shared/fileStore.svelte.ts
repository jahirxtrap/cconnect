import type { Snippet } from "svelte";
import { keepUnchanged } from "$lib/data/stableList";
import { t } from "$lib/i18n/index.svelte";
import { downloadUrl, sharedApi, type FileApi, type SharedEntry, type TempHolder } from "$lib/services/sharedApi";
import { SharedWatch } from "$lib/services/sharedWatch.svelte";
import { sharedUploads, type UploadTarget } from "$lib/services/uploadApi";
import type { IconSource } from "$lib/ui/icons";

export interface FileWatch {
  readonly entries: SharedEntry[] | null;
  readonly role: string;
  readonly holder: TempHolder | null;
  connect(): void;
  close(): void;
  watch(path: string): void;
  refresh(): void;
}

export interface FileOutage {
  icon: IconSource;
  text: string;
  detail: string;
}

export interface FilePlace {
  path: string;
}

export interface FileStore {
  readonly id: string;
  readonly title: string;
  readonly watch: FileWatch;
  readonly place?: FilePlace;
  readonly api: FileApi;
  readonly uploads: UploadTarget;
  readonly shared: boolean;
  readonly root?: string;
  readonly lobby?: Snippet<[open: (path: string) => void]>;
  readonly lobbyOptions?: Snippet;
  urlOf(path: string): string;
  nameOf?(path: string): string | undefined;
  lost?(path: string): boolean;
  toShared?: (path: string) => Promise<string | null>;
  outage?: () => FileOutage | null;
  onBack?: () => void;
}

export class ListedWatch implements FileWatch {
  entries = $state.raw<SharedEntry[] | null>(null);
  readonly role = "";
  readonly holder = null;

  #list: (path: string) => Promise<SharedEntry[] | null>;
  #lobby: () => Promise<void>;
  #path = "";
  #asked = 0;
  #listed = new Map<string, SharedEntry[]>();

  constructor(list: (path: string) => Promise<SharedEntry[] | null>, lobby: () => Promise<void>) {
    this.#list = list;
    this.#lobby = lobby;
  }

  connect() {}

  close() {}

  watch(path: string) {
    this.#path = path;
    const known = path ? this.#listed.get(path) : [];
    this.entries = known ?? null;
    if (!path) void this.#lobby();
    else if (!known) void this.#load();
  }

  refresh() {
    this.#listed.clear();
    void this.#lobby();
    if (this.#path) void this.#load();
  }

  async #load() {
    const asked = ++this.#asked;
    const path = this.#path;
    const found = await this.#list(path);
    if (found) {
      this.#listed.set(path, found);
    } else {
      this.#listed.clear();
      await this.#lobby();
    }
    if (asked !== this.#asked || path !== this.#path) return;
    this.entries = keepUnchanged(this.entries, found ?? [], (entry) => entry.file);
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
