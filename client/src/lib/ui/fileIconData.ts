import type { LucideIconData } from "@lucide/svelte";

const SHEET = [
  "M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z",
  "M14 2v5a1 1 0 0 0 1 1h5",
];

/** A mark drawn on the same sheet as Lucide's own file icons. */
export const fileIconData = (name: string, ...mark: string[]): LucideIconData => ({
  name,
  size: 24,
  node: [...SHEET, ...mark].map((d) => ["path", { d }]),
});
