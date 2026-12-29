import { untrack } from "svelte";

export class Countdown {
  now = $state(Date.now());

  constructor(until: () => number | null, unitOf: (left: number) => number) {
    $effect(() => {
      const end = until();
      if (end === null) return;
      let timer: ReturnType<typeof setTimeout> | undefined;
      const step = () => {
        this.now = Date.now();
        const left = end - this.now;
        if (left > 0) timer = setTimeout(step, ((left - 1) % unitOf(left)) + 1);
      };
      untrack(step);
      return () => clearTimeout(timer);
    });
  }

  left(until: number): number {
    return Math.max(0, until - this.now);
  }
}

export class Ticker {
  now = $state(Date.now());

  constructor(every: number, active: () => boolean = () => true) {
    $effect(() => {
      if (!active()) return;
      this.now = Date.now();
      const timer = setInterval(() => (this.now = Date.now()), every);
      return () => clearInterval(timer);
    });
  }
}
