interface Left<T> {
  from: T;
  at: T;
  turn: number;
}

export interface Onward {
  turn: number;
  go: () => void;
}

const KEPT = 50;

let turns = 0;

export const latest = (steps: (Onward | null)[]): Onward | null =>
  steps.reduce((last, step) => (step && (!last || step.turn > last.turn) ? step : last), null);

export class Trails<T> {
  #left = $state.raw<Record<string, Left<T>[]>>({});
  readonly #same: (one: T, other: T) => boolean;

  constructor(same: (one: T, other: T) => boolean) {
    this.#same = same;
  }

  leave(key: string, place: () => T, step: () => void) {
    const from = place();
    const earlier = this.#last(key, from) ? this.#left[key] : [];
    step();
    const at = place();
    if (!this.#same(from, at)) this.#put(key, [...earlier, { from, at, turn: ++turns }]);
  }

  ahead(key: string, place: T, reach: (place: T) => (() => void) | null): Onward | null {
    const last = this.#last(key, place);
    const step = last && reach(last.from);
    if (!step) return null;
    const go = () => {
      this.#put(key, this.#left[key].slice(0, -1));
      step();
    };
    return { turn: last.turn, go };
  }

  clear() {
    this.#left = {};
  }

  #last(key: string, place: T): Left<T> | null {
    const last = this.#left[key]?.at(-1);
    return last && this.#same(last.at, place) ? last : null;
  }

  #put(key: string, left: Left<T>[]) {
    const { [key]: _, ...others } = this.#left;
    this.#left = Object.fromEntries([...Object.entries(others), [key, left]].slice(-KEPT));
  }
}
