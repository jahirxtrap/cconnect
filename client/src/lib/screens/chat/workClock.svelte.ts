import { formatDuration } from "$lib/data/format";
import { settings } from "$lib/data/settings.svelte";
import { MILLIS_PER_SECOND } from "$lib/data/time";

export class WorkClock {
  #now = $state(Date.now());

  constructor(since: () => number | null) {
    $effect(() => {
      if (since() === null || !settings.showElapsedTime) return;
      this.#now = Date.now();
      const timer = setInterval(() => (this.#now = Date.now()), MILLIS_PER_SECOND);
      return () => clearInterval(timer);
    });
  }

  workedFor(since: number | null): string | false {
    if (since === null || !settings.showElapsedTime) return false;
    const seconds = Math.floor((this.#now - since) / MILLIS_PER_SECOND);
    return seconds > 0 && formatDuration(seconds * MILLIS_PER_SECOND);
  }
}
