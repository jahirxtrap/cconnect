import { untrack } from "svelte";

const TITLE_BAR_ATTRIBUTE = "data-title-bar";

export const TITLE_BAR = { [TITLE_BAR_ATTRIBUTE]: "" };

export const titleBarCover = $state({ count: 0 });

export const holdTitleBarCover = () => {
  untrack(() => titleBarCover.count++);
  return () => {
    titleBarCover.count--;
  };
};

export const coverTitleBar = (_node: HTMLElement) => ({ destroy: holdTitleBarCover() });

export const keepOnTitleBar = (event: Event) => {
  if (event.target instanceof Element && event.target.closest(`[${TITLE_BAR_ATTRIBUTE}]`)) event.preventDefault();
};
