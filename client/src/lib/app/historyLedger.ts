import { on } from "svelte/events";
import { createSubscriber } from "svelte/reactivity";

const native = window.navigation as Navigation | undefined;

const rewinds: number[] = [];

const observe = createSubscriber((update) => native && on(native, "currententrychange", update));

const quietly = ({ committed, finished }: NavigationResult) => {
  committed?.catch(() => undefined);
  finished?.catch(() => undefined);
};

export const canRetreat = () => {
  observe();
  return native ? native.canGoBack : window.history.length > 1;
};

export const canAdvance = () => {
  observe();
  return native?.canGoForward ?? false;
};

export const pushEntry = (state: unknown, url: string) => window.history.pushState(state, "", url);

export const replaceEntry = (state: unknown, url: string) => window.history.replaceState(state, "", url);

export const pendingRewind = () => rewinds.reduce((sum, steps) => sum + steps, 0);

export const rewind = (steps: number) => {
  rewinds.push(steps);
  window.history.go(-steps);
};

export const retreat = () => {
  if (!native) window.history.back();
  else if (native.canGoBack) quietly(native.back());
};

export const advance = () => {
  if (native?.canGoForward) quietly(native.forward());
};

export const landed = () => rewinds.shift() !== undefined;
