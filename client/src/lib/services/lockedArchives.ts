import { fileNameOf } from "$lib/data/paths";
import { passwordPrompt } from "$lib/ui/passwordPrompt.svelte";
import { baseUrlOf, type Profile } from "./backend.svelte";
import type { HttpClient, HttpResult } from "./http";

const LOCKED = 423;

export interface ArchivePlace {
  profile: Profile;
  root: string;
  path: string;
}

/** What an archive answers when the person leaves without giving its password. */
export const LEFT_LOCKED = Symbol("left-locked");

type Unlocked = true | null | typeof LEFT_LOCKED;

const keys = new Map<string, string>();
const unlocking = new Map<string, Promise<Unlocked>>();

const placeId = ({ profile, root, path }: ArchivePlace) => `${baseUrlOf(profile)}${root}|${path}`;

export const archiveKey = (place: ArchivePlace): string => keys.get(placeId(place)) ?? "";

const askFor = async (id: string, path: string, client: HttpClient, route: string): Promise<Unlocked> => {
  for (let wrong = false; ; wrong = true) {
    const password = await passwordPrompt.ask(fileNameOf(path), wrong);
    if (password === null) return LEFT_LOCKED;
    const { data, status } = await client.call<{ key: string }>("POST", route, undefined, { path, password });
    if (data?.key) {
      keys.set(id, data.key);
      return true;
    }
    if (status !== LOCKED) return null;
  }
};

const unlock = (id: string, path: string, client: HttpClient, route: string): Promise<Unlocked> => {
  const asked = unlocking.get(id) ?? askFor(id, path, client, route).finally(() => unlocking.delete(id));
  unlocking.set(id, asked);
  return asked;
};

/** Runs something on an archive, asking for its password until it opens or the person leaves. */
export const onArchive = async <T>(
  place: ArchivePlace,
  client: HttpClient,
  unlockRoute: string,
  run: (key: string) => Promise<HttpResult<T>>,
): Promise<T | null | typeof LEFT_LOCKED> => {
  const id = placeId(place);
  for (;;) {
    const key = archiveKey(place);
    const result = await run(key);
    if (result.ok) return result.data ?? ({} as T);
    if (result.status !== LOCKED) return null;
    if (key !== archiveKey(place)) continue;
    keys.delete(id);
    const unlocked = await unlock(id, place.path, client, unlockRoute);
    if (unlocked !== true) return unlocked;
  }
};

export const opensArchive = async (place: ArchivePlace, client: HttpClient, unlockRoute: string): Promise<boolean> => {
  const opened = await onArchive(place, client, unlockRoute, (key) => client.call("GET", unlockRoute, { path: place.path, key }));
  return opened !== null && opened !== LEFT_LOCKED;
};
