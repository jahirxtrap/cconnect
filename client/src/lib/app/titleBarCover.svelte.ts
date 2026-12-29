import { untrack } from "svelte";
import { pushDismiss } from "./dismissStack";

const TITLE_BAR_ATTRIBUTE = "data-title-bar";

export const TITLE_BAR = { [TITLE_BAR_ATTRIBUTE]: "" };

export const titleBarCover = $state({ count: 0 });

export const holdTitleBarCover = () => {
  untrack(() => titleBarCover.count++);
  return () => {
    titleBarCover.count--;
  };
};

export const coverScreen = (dismiss: () => void) => {
  const release = pushDismiss(dismiss);
  const uncover = holdTitleBarCover();
  return () => {
    release();
    uncover();
  };
};

export const keepOnTitleBar = (event: Event) => {
  if (event.target instanceof Element && event.target.closest(`[${TITLE_BAR_ATTRIBUTE}]`)) event.preventDefault();
};
