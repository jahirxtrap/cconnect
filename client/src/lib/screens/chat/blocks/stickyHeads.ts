import { getContext, setContext } from "svelte";

const STICKY_HEADS = Symbol("sticky-heads");
const COLLAPSE_IN_PLACE = Symbol("collapse-in-place");
const COLUMN_SHIFT = Symbol("column-shift");

type CollapseInPlace = (block: HTMLElement, collapse: () => void) => Promise<void>;
type ColumnShift = () => number;

export const provideStickyHeads = (fills: string[] | null) => setContext(STICKY_HEADS, fills);

export const stickyHeads = (): string[] | null => getContext<string[] | null | undefined>(STICKY_HEADS) ?? null;

export const provideCollapseInPlace = (collapse: CollapseInPlace) => setContext(COLLAPSE_IN_PLACE, collapse);

export const collapseInPlace = (): CollapseInPlace | null => getContext<CollapseInPlace | undefined>(COLLAPSE_IN_PLACE) ?? null;

export const provideColumnShift = (shift: ColumnShift) => setContext(COLUMN_SHIFT, shift);

export const columnShift = (): ColumnShift | null => getContext<ColumnShift | undefined>(COLUMN_SHIFT) ?? null;
