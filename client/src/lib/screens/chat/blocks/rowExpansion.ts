import { getContext, setContext } from "svelte";
import type { ChatMessage } from "$lib/data/chatModels";
import type { BlockExpansion, BlockKey } from "../blockExpansion.svelte";

const ROW_EXPANSION = Symbol("row-expansion");

export interface RowExpansion {
  isOpen: (key: BlockKey, unset?: boolean) => boolean;
  toggle: (key: BlockKey, unset?: boolean) => void;
}

export const startsOpen = (row: ChatMessage): boolean => row.findings !== null;

export const rowsOf = (expansion: () => BlockExpansion, grow: (change: () => void) => void): RowExpansion => ({
  isOpen: (key, unset) => expansion().isOpen(key, unset),
  toggle: (key, unset) => grow(() => expansion().set(key, !expansion().isOpen(key, unset))),
});

export const provideRowExpansion = (rows: RowExpansion) => setContext(ROW_EXPANSION, rows);

export const rowExpansion = (): RowExpansion | null => getContext<RowExpansion | undefined>(ROW_EXPANSION) ?? null;
