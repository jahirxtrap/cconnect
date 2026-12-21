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

export interface FileStore {
  readonly id: string;
  readonly title: string;
  readonly watch: FileWatch;
  readonly api: FileApi;
  readonly uploads: UploadTarget;
  readonly shared: boolean;
  urlOf(path: string): string;
  toShared?: (path: string, onProgress: (value: number) => void, signal: AbortSignal) => Promise<string | null>;
  outage?: () => FileOutage | null;
  onBack?: () => void;
}

export class ListedWatch implements FileWatch {
  entries = $state.raw<SharedEntry[] | null>(null);
  readonly role = "";
  readonly holder = null;

  #list: (path: string) => Promise<SharedEntry[] | null>;
  #path = "";
  #asked = 0;
  #listed = new Map<string, SharedEntry[]>();

  constructor(list: (path: string) => Promise<SharedEntry[] | null>) {
    this.#list = list;
  }

  connect() {}

  close() {}

  watch(path: string) {
    this.#path = path;
    const known = this.#listed.get(path);
    this.entries = known ?? null;
    if (!known) void this.#load();
  }

  refresh() {
    this.#listed.clear();
    void this.#load();
  }

  async #load() {
    const asked = ++this.#asked;
    const path = this.#path;
    const found = await this.#list(path);
    if (asked !== this.#asked) return;
    if (found) this.#listed.set(path, found);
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
