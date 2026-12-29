import { isEditing } from "$lib/data/paneFocus.svelte";

const MOVES = ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"];

const mark = (moving: boolean) => document.documentElement.toggleAttribute("data-keyboard", moving);

window.addEventListener(
  "keydown",
  ({ key }) => {
    if (key === "Tab" || (MOVES.includes(key) && !isEditing())) mark(true);
  },
  true,
);

window.addEventListener("pointerdown", () => mark(false), true);

export const focusFromKeyboard = (event: Event) => {
  if (!document.documentElement.hasAttribute("data-keyboard")) event.preventDefault();
};
