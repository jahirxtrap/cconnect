/** A library loaded the first time it is read, null until then. */
export class LazyLibrary<T> {
  readonly #load: () => Promise<T>;
  #value = $state.raw<T | null>(null);
  #asked = false;

  constructor(load: () => Promise<T>) {
    this.#load = load;
  }

  get value(): T | null {
    if (!this.#asked) {
      this.#asked = true;
      void this.#load().then(
        (value) => (this.#value = value),
        () => (this.#asked = false),
      );
    }
    return this.#value;
  }
}
