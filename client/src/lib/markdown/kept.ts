const MOST_CHARACTERS = 4_000_000;

export class Kept<T extends string | string[]> {
  readonly #entries = new Map<string, T>();
  #characters = 0;

  get(key: string): T | null {
    const value = this.#entries.get(key);
    if (value === undefined) return null;
    this.#entries.delete(key);
    this.#entries.set(key, value);
    return value;
  }

  set(key: string, value: T) {
    this.#drop(key);
    this.#entries.set(key, value);
    this.#characters += this.#sizeOf(value);
    for (const oldest of this.#entries.keys()) {
      if (this.#characters <= MOST_CHARACTERS) return;
      this.#drop(oldest);
    }
  }

  forget(start: string) {
    for (const key of [...this.#entries.keys()]) if (key.startsWith(start)) this.#drop(key);
  }

  #drop(key: string) {
    const value = this.#entries.get(key);
    if (value === undefined) return;
    this.#characters -= this.#sizeOf(value);
    this.#entries.delete(key);
  }

  #sizeOf(value: T): number {
    return typeof value === "string" ? value.length : value.reduce((total, piece) => total + piece.length, 0);
  }
}
