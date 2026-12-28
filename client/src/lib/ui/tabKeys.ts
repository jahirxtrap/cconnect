import { on } from "svelte/events";

const STEPS: Record<string, (index: number, count: number) => number> = {
  ArrowRight: (index, count) => (index + 1) % count,
  ArrowLeft: (index, count) => (index - 1 + count) % count,
  Home: () => 0,
  End: (_index, count) => count - 1,
};

export const tabPress = (pick: () => void, close?: () => void) => (event: KeyboardEvent) => {
  if (event.target !== event.currentTarget) return;
  if (event.key === "Enter" || event.key === " ") pick();
  else if (event.key === "Delete" && close) close();
  else return;
  event.preventDefault();
};

export const tabKeys = (list: HTMLElement) =>
  on(list, "keydown", (event) => {
    const tabs = [...list.querySelectorAll<HTMLElement>('[role="tab"]')];
    const index = tabs.indexOf(event.target as HTMLElement);
    const next = STEPS[event.key]?.(index, tabs.length);
    if (index < 0 || next === undefined) return;
    event.preventDefault();
    tabs[next].focus();
  });
