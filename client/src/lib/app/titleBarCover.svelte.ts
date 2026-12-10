import { untrack } from "svelte";

export const titleBarCover = $state({ dialogs: 0, views: 0 });

type Layer = keyof typeof titleBarCover;

const hold = (layer: Layer) => {
  untrack(() => titleBarCover[layer]++);
  return () => {
    titleBarCover[layer]--;
  };
};

export const holdTitleBarCover = () => hold("dialogs");

export const coverTitleBar = (_node: HTMLElement) => ({ destroy: hold("views") });
