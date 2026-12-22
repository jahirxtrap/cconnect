import { MILLIS_PER_SECOND } from "./time";
import type { LimitWindow } from "./usageWindows";

const keyOf = (environmentId: string | null, account: string) => `${environmentId ?? ""}:${account}`;

const resetOf = (window: LimitWindow) => (window.resetsAt === null ? Infinity : window.resetsAt * MILLIS_PER_SECOND);

const renewed = (window: LimitWindow): LimitWindow => ({ ...window, percent: 0, resetsAt: null, severity: null });

class LiveLimits {
  #windows = $state<Record<string, LimitWindow[]>>({});
  #expiries = new Map<string, ReturnType<typeof setTimeout>>();

  of(environmentId: string | null, account: string): LimitWindow[] | null {
    return this.#windows[keyOf(environmentId, account)] ?? null;
  }

  set(environmentId: string | null, account: string, windows: LimitWindow[]) {
    const key = keyOf(environmentId, account);
    const current = windows.map((window) => (resetOf(window) > Date.now() ? window : renewed(window)));
    this.#windows[key] = current;
    clearTimeout(this.#expiries.get(key));
    this.#expiries.delete(key);
    const next = Math.min(...current.map(resetOf));
    if (next !== Infinity) {
      this.#expiries.set(key, setTimeout(() => this.set(environmentId, account, current), next - Date.now()));
    }
  }
}

export const liveLimits = new LiveLimits();
