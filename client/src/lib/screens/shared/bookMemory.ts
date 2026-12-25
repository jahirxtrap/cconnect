import { store } from "$lib/platform/storage";

const PLACES_KEY = "bookPlaces";
const SCALE_KEY = "bookScale";
const PLACES_KEPT = 100;

type Place = [url: string, cfi: string];

const places = (): Place[] => store.get<Place[]>(PLACES_KEY, []);

export const bookPlace = (url: string): string | null => places().find(([known]) => known === url)?.[1] ?? null;

export const keepBookPlace = (url: string, cfi: string) =>
  store.set<Place[]>(PLACES_KEY, [[url, cfi] as Place, ...places().filter(([known]) => known !== url)].slice(0, PLACES_KEPT));

export const bookScale = (): number => store.get(SCALE_KEY, 1);

export const keepBookScale = (scale: number) => store.set(SCALE_KEY, scale);
