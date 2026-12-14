export interface PendingFork {
  id: string;
  title: string;
}

class PendingForks {
  #items = $state<Record<string, PendingFork>>({});

  of(sessionId: string | null | undefined): PendingFork | null {
    return sessionId ? (this.#items[sessionId] ?? null) : null;
  }

  add(fork: PendingFork) {
    this.#items = { ...this.#items, [fork.id]: fork };
  }

  remove(id: string) {
    const { [id]: _done, ...rest } = this.#items;
    this.#items = rest;
  }
}

export const pendingForks = new PendingForks();
