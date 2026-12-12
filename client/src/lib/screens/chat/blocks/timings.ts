import { getContext, setContext } from "svelte";

const TIMINGS = Symbol("timings");

export const provideTimings = (shown: () => boolean) => setContext(TIMINGS, shown);

export const timingsShown = (): (() => boolean) => getContext<(() => boolean) | undefined>(TIMINGS) ?? (() => false);
