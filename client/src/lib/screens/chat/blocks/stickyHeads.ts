import { getContext, setContext } from "svelte";

const STICKY_HEADS = Symbol("sticky-heads");
const CHANGE_IN_PLACE = Symbol("change-in-place");
const COLUMN_SHIFT = Symbol("column-shift");

type ChangeInPlace = (block: HTMLElement, change: () => void) => Promise<void>;
type ColumnShift = () => number;

export interface StickyHeads {
  fills: string[];
  level: number;
}

export const provideStickyHeads = (heads: StickyHeads | null) => setContext(STICKY_HEADS, heads);

export const stickyHeads = (): StickyHeads | null => getContext<StickyHeads | null | undefined>(STICKY_HEADS) ?? null;

export const provideChangeInPlace = (change: ChangeInPlace) => setContext(CHANGE_IN_PLACE, change);

export const changeInPlace = (): ChangeInPlace | null => getContext<ChangeInPlace | undefined>(CHANGE_IN_PLACE) ?? null;

export const provideColumnShift = (shift: ColumnShift) => setContext(COLUMN_SHIFT, shift);

export const columnShift = (): ColumnShift | null => getContext<ColumnShift | undefined>(COLUMN_SHIFT) ?? null;
