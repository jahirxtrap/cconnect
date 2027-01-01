import { COMPACT_WIDTH } from "$lib/platform/layout.svelte";

const WIDE_WIDTH = 880;

interface ColumnLimits {
  wide: number;
  other: number;
}

export const CARD_CLASS = "rounded-panel bg-card p-3.5";

export const isNarrow = (width: number): boolean => width < COMPACT_WIDTH;

export const evenColumns = (count: number, width: number, limits: ColumnLimits): number => {
  for (let columns = Math.min(count, width >= WIDE_WIDTH ? limits.wide : limits.other); columns > 1; columns--) {
    if (count % columns === 0) return columns;
  }
  return 1;
};

export const gridOf = (columns: number): string => `grid-template-columns: repeat(${columns}, minmax(0, 1fr))`;
