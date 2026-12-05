import { untrack } from "svelte";

export const titleBarCover = $state({ count: 0 });

export const holdTitleBarCover = () => {
  untrack(() => titleBarCover.count++);
  return () => {
    titleBarCover.count--;
  };
};

export const coverTitleBar = (_node: HTMLElement) => ({ destroy: holdTitleBarCover() });
