import { getContext, setContext } from "svelte";

const STICKY_HEADS = Symbol("sticky-heads");
const COLLAPSE_IN_PLACE = Symbol("collapse-in-place");

type CollapseInPlace = (block: HTMLElement, collapse: () => void) => Promise<void>;

export const provideStickyHeads = (fills: string[] | null) => setContext(STICKY_HEADS, fills);

export const stickyHeads = (): string[] | null => getContext<string[] | null | undefined>(STICKY_HEADS) ?? null;

export const provideCollapseInPlace = (collapse: CollapseInPlace) => setContext(COLLAPSE_IN_PLACE, collapse);

export const collapseInPlace = (): CollapseInPlace | null => getContext<CollapseInPlace | undefined>(COLLAPSE_IN_PLACE) ?? null;
