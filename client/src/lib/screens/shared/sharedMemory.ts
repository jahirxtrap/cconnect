import { Recent } from "$lib/data/recent";
import type { SharedEntry } from "$lib/services/sharedApi";
import type { SharedLocation } from "./sharedUrl";

const REMEMBERED = 50;

const listings = new Recent<string, SharedEntry[]>(REMEMBERED);
const places = new Recent<string, SharedLocation>(REMEMBERED);

export const recallPlace = (slot: string): SharedLocation | undefined => places.get(slot);

export const rememberPlace = (slot: string, place: SharedLocation) => {
  places.set(slot, place);
};

export const recallShared = (slot: string): SharedEntry[] | undefined => listings.get(slot);

export const rememberShared = (slot: string, entries: SharedEntry[]) => {
  listings.set(slot, entries);
};
