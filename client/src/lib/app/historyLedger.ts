import { on } from "svelte/events";
import { createSubscriber } from "svelte/reactivity";

const native = window.navigation as Navigation | undefined;

const rewinds: number[] = [];

const observe = createSubscriber((update) => native && on(native, "currententrychange", update));

let ahead = false;

native?.addEventListener("currententrychange", ({ navigationType, from }) => {
  ahead = navigationType === "traverse" && from.index < (native.currentEntry?.index ?? 0);
});

export const movedAhead = () => ahead;

const quietly = ({ committed, finished }: NavigationResult) => {
  committed?.catch(() => undefined);
  finished?.catch(() => undefined);
};

export const canRetreat = () => {
  observe();
  return native ? native.canGoBack : window.history.length > 1;
};

const screenAhead = () => {
  const next = native?.entries()[(native.currentEntry?.index ?? 0) + 1];
  return !!next && !next.getState();
};

export const canAdvance = () => {
  observe();
  return screenAhead();
};

export const currentUrl = () => {
  observe();
  return window.location.href;
};

export const pushEntry =(state: unknown, url: string) => {
  window.history.pushState(state, "", url);
  native?.updateCurrentEntry({ state });
};

export const replaceEntry = (state: unknown, url: string) => {
  window.history.replaceState(state, "", url);
  native?.updateCurrentEntry({ state });
};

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
  if (native && screenAhead()) quietly(native.forward());
};

export const landed = () => rewinds.shift() !== undefined;

export const rewound = async () => {
  while (rewinds.length) await new Promise((resolve) => window.addEventListener("popstate", resolve, { once: true }));
};
