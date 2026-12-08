import { createSubscriber } from "svelte/reactivity";

let own = [window.history.length - 1];
let settled = window.history.length;
let forward = 0;
let retreating = false;
let advancing = false;
const rewinds: number[] = [];
let changed = () => {};

const observe = createSubscriber((update) => {
  changed = update;
  return () => (changed = () => {});
});

const ahead = () => (window.history.length === settled ? forward : 0);

const position = () => window.history.length - 1 - ahead();

const retreatTarget = () => {
  const shown = own.filter((entry) => entry <= position());
  return shown.at(-2) ?? (shown.at(-1) ?? position()) - 1;
};

export const canRetreat = () => {
  observe();
  return retreatTarget() >= 0;
};

export const canAdvance = () => {
  observe();
  return ahead() > 0;
};

export const pushEntry = (state: unknown, url: string) => {
  const from = position();
  window.history.pushState(state, "", url);
  const top = window.history.length - 1;
  const dropped = Math.max(0, from + 1 - top);
  own = [...own.filter((entry) => entry <= from && entry >= dropped).map((entry) => entry - dropped), top];
  settled = window.history.length;
  forward = 0;
  retreating = false;
  advancing = false;
  changed();
};

export const replaceEntry = (state: unknown, url: string) => window.history.replaceState(state, "", url);

export const pendingRewind = () => rewinds.reduce((sum, steps) => sum + steps, 0);

export const rewind = (steps: number) => {
  forward = ahead() + steps;
  settled = window.history.length;
  rewinds.push(steps);
  window.history.go(-steps);
};

export const retreat = () => {
  if (retreating) return;
  const at = position();
  const target = retreatTarget();
  if (target < 0) return;
  forward = ahead() + at - target;
  settled = window.history.length;
  retreating = true;
  window.history.go(target - at);
};

export const advance = () => {
  if (ahead() <= 0) return;
  advancing = true;
  window.history.forward();
};

const settle = () => {
  if (rewinds.shift() !== undefined) return true;
  if (retreating) {
    retreating = false;
  } else if (advancing) {
    advancing = false;
    forward = ahead() - 1;
    settled = window.history.length;
  } else {
    forward = ahead() + 1;
    settled = window.history.length;
  }
  return false;
};

export const landed = () => {
  const rewound = settle();
  changed();
  return rewound;
};
