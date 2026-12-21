import { getContext, setContext } from "svelte";
import { NO_CALLS, type LiveCalls } from "$lib/data/chatModels";

const LIVE_CALLS = Symbol("live-calls");

export interface CallsInView {
  calls: LiveCalls;
  backgroundIds: string[];
}

const NONE: CallsInView = { calls: NO_CALLS, backgroundIds: [] };

export const provideLiveCalls = (live: () => CallsInView) => setContext(LIVE_CALLS, live);

export const liveCalls = (): (() => CallsInView) => getContext<(() => CallsInView) | undefined>(LIVE_CALLS) ?? (() => NONE);
