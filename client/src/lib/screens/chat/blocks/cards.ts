import { getContext, setContext } from "svelte";

const CARD_FRAME = Symbol("card-frame");

type CardFrame = "card" | "attached";

export const cardFrame = (): CardFrame | null => getContext<CardFrame | undefined>(CARD_FRAME) ?? null;

export const provideCardFrame = (frame: CardFrame) => setContext(CARD_FRAME, frame);
