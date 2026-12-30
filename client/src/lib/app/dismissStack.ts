import { tick } from "svelte";
import { createSubscriber } from "svelte/reactivity";
import { isTauri } from "$lib/platform";
import { coverSelection } from "$lib/platform/selection";
import { pendingRewind, pushEntry, replaceEntry, rewind } from "./historyLedger";

type Handler = () => void;

interface Layer {
  handler: Handler;
  modal: boolean;
}

interface LayerOptions {
  modal?: boolean;
  covering?: boolean;
}

const stack: Layer[] = [];

let changed = () => {};

const observe = createSubscriber((update) => {
  changed = update;
  return () => (changed = () => {});
});

let settling = false;

const depth = () => (window.history.state as { dismiss?: number } | null)?.dismiss ?? 0;

const surplus = () => depth() - pendingRewind() - stack.length;

export const settleLayers = () => {
  settling = false;
  const extra = surplus();
  if (extra > 0) rewind(extra);
};

const recordForBrowser = () => {
  const record = surplus() < 0 ? pushEntry : replaceEntry;
  record({ dismiss: stack.length }, window.location.href);
};

export const pushDismiss = (handler: Handler, { modal = true, covering = true }: LayerOptions = {}) => {
  const layer = { handler, modal };
  const uncover = covering ? coverSelection() : undefined;
  stack.push(layer);
  changed();
  if (!isTauri) recordForBrowser();
  return () => {
    const index = stack.lastIndexOf(layer);
    if (index < 0) return;
    stack.splice(index, 1);
    changed();
    uncover?.();
    if (settling) return;
    settling = true;
    queueMicrotask(settleLayers);
  };
};

export const dismissTop = () => {
  const layer = stack.at(-1);
  if (!layer) return false;
  layer.handler();
  return true;
};

export const dismissAll = async () => {
  for (const { handler } of [...stack].reverse()) handler();
  await tick();
};

export const dismissPending = () => {
  observe();
  return stack.length > 0;
};

export const dismissOpen = () => stack.some((layer) => layer.modal);
