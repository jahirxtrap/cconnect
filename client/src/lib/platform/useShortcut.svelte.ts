import { shortcuts, type ShortcutHandler, type ShortcutScope } from "./shortcuts.svelte";

export const useShortcut = (
  id: string,
  handler: ShortcutHandler,
  when: () => boolean = () => true,
  scope?: ShortcutScope,
) => {
  $effect(() => (when() ? shortcuts.register(id, handler, scope) : undefined));
};

interface TabActions {
  step: (delta: number) => boolean | void;
  canStep?: () => boolean;
  create?: () => boolean | void;
  canCreate?: () => boolean;
  close?: () => boolean | void;
  move?: (delta: number) => boolean | void;
  pick?: ShortcutHandler;
}

/** Answers the tab shortcuts for the tabs of one place. */
export const useTabShortcuts = (scope: ShortcutScope, actions: TabActions) => {
  const { step, canStep, create, canCreate, close, move, pick } = actions;
  useShortcut("tab.next", () => step(1), canStep, scope);
  useShortcut("tab.previous", () => step(-1), canStep, scope);
  if (create) useShortcut("tab.new", () => create(), canCreate, scope);
  if (close) useShortcut("tab.close", () => close(), undefined, scope);
  if (pick) useShortcut("tab.pick", pick, undefined, scope);
  if (!move) return;
  useShortcut("tab.moveNext", () => move(1), undefined, scope);
  useShortcut("tab.movePrevious", () => move(-1), undefined, scope);
};
