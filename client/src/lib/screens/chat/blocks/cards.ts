import { getContext, setContext } from "svelte";

const CARD_FRAME = Symbol("card-frame");

interface CardFrame {
  depth: number;
  joins: boolean;
}

const OUTERMOST: CardFrame = { depth: 0, joins: false };

export const cardFrame = (): CardFrame => getContext<CardFrame | undefined>(CARD_FRAME) ?? OUTERMOST;

export const provideCardFrame = (frame: CardFrame) => setContext(CARD_FRAME, frame);
