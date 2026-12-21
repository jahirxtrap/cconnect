import { store } from "$lib/platform/storage";
import type { ClashPolicy } from "$lib/services/sharedApi";
import { sharedUploads, uploadFile, type UploadTarget } from "$lib/services/uploadApi";
import { Peek } from "$lib/ui/peek.svelte";

const COLLAPSED_KEY = "transfers.collapsed";

export type TransferKind = "upload" | "download";
export type TransferStatus = "active" | "done" | "failed";
export type SavedFile = string | Blob;

export type TransferRun = (
  onProgress: (value: number) => void,
  signal: AbortSignal,
  keep: (saved: SavedFile) => void,
  land: (url: string) => void,
) => Promise<boolean | null>;

export interface Transfer {
  id: number;
  kind: TransferKind;
  name: string;
  dir: string;
  place: string;
  url: string;
  saved: SavedFile | null;
  progress: number;
  status: TransferStatus;
}

class TransferManager {
  items = $state<Transfer[]>([]);
  closing = $state(false);
  gone = $state<string | null>(null);
  readonly peek = new Peek();

  #nextId = 0;
  #cancelled = new Set<number>();
  #aborts = new Map<number, AbortController>();
  #progressAt = new Map<number, number>();

  get collapsed() {
    return store.get(COLLAPSED_KEY, false);
  }

  set collapsed(value: boolean) {
    store.set(COLLAPSED_KEY, value);
  }

  get active() {
    return this.items.filter((item) => item.status === "active");
  }

  get finished() {
    return this.items.filter((item) => item.status !== "active");
  }

  get progress() {
    if (!this.items.length) return 0;
    const total = this.items.reduce((sum, item) => sum + (item.status === "active" ? item.progress : 1), 0);
    return total / this.items.length;
  }

  get count() {
    const running = this.active.length > 0;
    return `${running ? this.finished.length + 1 : this.items.length}/${this.items.length}`;
  }

  requestClose() {
    if (this.active.length) this.closing = true;
    else this.dismiss();
  }

  flowingTo(prefix: string, withinMs: number) {
    const since = Date.now() - withinMs;
    return this.items.some(
      (item) => item.status === "active" && item.url.startsWith(prefix) && (this.#progressAt.get(item.id) ?? 0) > since,
    );
  }

  async upload(file: File, dir: string, policy: ClashPolicy = "keep", target: UploadTarget = sharedUploads()): Promise<string | null> {
    const id = this.#start("upload", file.name, dir, "", target.key);
    const abort = new AbortController();
    this.#aborts.set(id, abort);
    const uploaded = await uploadFile(
      file,
      (progress) => this.#patch(id, { progress }),
      target,
      dir ? `${dir}/${file.name}` : file.name,
      abort.signal,
      policy,
    );
    this.#settle(id, uploaded !== null);
    return uploaded?.path ?? null;
  }

  async task(kind: TransferKind, name: string, run: TransferRun, url = "") {
    const id = this.#start(kind, name, "", url);
    const abort = new AbortController();
    this.#aborts.set(id, abort);
    try {
      const done = await run(
        (progress) => this.#patch(id, { progress }),
        abort.signal,
        (saved) => this.#patch(id, { saved }),
        (landed) => this.#patch(id, { url: landed }),
      );
      if (done === null) this.#drop(id);
      else this.#settle(id, done);
      return done === true;
    } catch {
      this.#settle(id, false);
      return false;
    }
  }

  download(name: string, run: TransferRun, url = "") {
    this.peek.show();
    return this.task("download", name, run, url);
  }

  cancel(id: number) {
    this.#cancelled.add(id);
    this.#aborts.get(id)?.abort();
    this.#aborts.delete(id);
    this.items = this.items.filter((item) => !(item.id === id && item.status === "active"));
  }

  clearFinished() {
    this.items = this.active;
  }

  dismiss() {
    this.items.filter((item) => item.status === "active").forEach((item) => this.cancel(item.id));
    this.items = [];
  }

  #start(kind: TransferKind, name: string, dir: string, url = "", place = "") {
    const id = ++this.#nextId;
    this.items = [...this.items, { id, kind, name, dir, place, url, saved: null, progress: 0, status: "active" }];
    return id;
  }

  #drop(id: number) {
    this.#aborts.delete(id);
    this.#progressAt.delete(id);
    this.#cancelled.delete(id);
    this.items = this.items.filter((item) => item.id !== id);
  }

  #settle(id: number, saved: boolean) {
    this.#aborts.delete(id);
    this.#progressAt.delete(id);
    if (this.#cancelled.delete(id)) return;
    this.#patch(id, { progress: 1, status: saved ? "done" : "failed" });
  }

  #patch(id: number, patch: Partial<Transfer>) {
    if (patch.progress !== undefined) this.#progressAt.set(id, Date.now());
    this.items = this.items.map((item) => (item.id === id ? { ...item, ...patch } : item));
  }
}

export const transfers = new TransferManager();
