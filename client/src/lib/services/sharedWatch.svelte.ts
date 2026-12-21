import { keepUnchanged } from "$lib/data/stableList";
import { backend, type Profile } from "./backend.svelte";
import { parseEntry, parseHolder, type SharedEntry, type TempHolder } from "./sharedApi";
import { ReconnectingSocket } from "./socket";

export class SharedWatch {
  entries = $state.raw<SharedEntry[] | null>(null);
  role = $state("");
  holder = $state.raw<TempHolder | null>(null);

  #socket: ReconnectingSocket;
  #path = "";

  constructor(profile: () => Profile = () => backend.active) {
    this.#socket = new ReconnectingSocket(
      "/shared/ws",
      {
        onOpen: () => this.#sendWatch(),
        onMessage: (message) => this.#apply(message),
      },
      profile,
    );
  }

  connect() {
    this.#socket.connect();
  }

  close() {
    this.#socket.close();
  }

  watch(path: string) {
    this.#path = path;
    this.entries = null;
    this.role = "";
    this.holder = null;
    this.#sendWatch();
  }

  refresh() {
    this.#sendWatch();
  }

  #sendWatch() {
    this.#socket.send({ type: "watch", path: this.#path });
  }

  #apply(message: Record<string, unknown>) {
    if (message.type !== "snapshot") return;
    if ((message.path ?? "") !== this.#path) return;
    const next = ((message.entries as Record<string, unknown>[]) ?? []).map(parseEntry);
    this.role = typeof message.role === "string" ? message.role : "";
    this.holder = parseHolder(message.temp_item as Record<string, unknown> | null);
    this.entries = keepUnchanged(this.entries, next, (entry) => entry.file);
  }
}
