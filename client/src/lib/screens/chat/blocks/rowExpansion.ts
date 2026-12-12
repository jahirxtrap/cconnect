import { getContext, setContext } from "svelte";
import type { BlockExpansion } from "../blockExpansion.svelte";

const ROW_EXPANSION = Symbol("row-expansion");

export interface RowExpansion {
  isOpen: (id: number) => boolean;
  toggle: (id: number) => void;
}

export const rowsOf = (expansion: () => BlockExpansion, grow: (change: () => void) => void): RowExpansion => ({
  isOpen: (id) => expansion().isOpen(id),
  toggle: (id) => grow(() => expansion().set(id, !expansion().isOpen(id))),
});

export const provideRowExpansion = (rows: RowExpansion) => setContext(ROW_EXPANSION, rows);

export const rowExpansion = (): RowExpansion | null => getContext<RowExpansion | undefined>(ROW_EXPANSION) ?? null;
