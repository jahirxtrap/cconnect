import { untrack } from "svelte";
import { fileNameOf, parentPath } from "$lib/data/paths";
import { backend, type Profile } from "./backend.svelte";
import { relativeFromUrl, type SharedEntry } from "./sharedApi";
import { SharedWatch } from "./sharedWatch.svelte";

interface Waiter {
  name: string;
  arrive: () => void;
}

interface Follower {
  name: string;
  seen: string | null | undefined;
  changed: () => void;
}

interface Reader {
  name: string;
  listed: (entry: SharedEntry | null) => void;
}

interface Folder {
  watch: SharedWatch;
  waiters: Set<Waiter>;
  followers: Set<Follower>;
  readers: Set<Reader>;
  stop: () => void;
}

interface Spot {
  key: string;
  folder: string;
  name: string;
  profile: Profile;
}

const folders = new Map<string, Folder>();

const entryOf = (entries: SharedEntry[], name: string) => {
  const entry = entries.find((item) => item.name === name);
  return entry && !entry.isDir && !entry.missing ? entry : null;
};

const fileOf = (entries: SharedEntry[], name: string) => {
  const entry = entryOf(entries, name);
  return entry?.size ? entry : null;
};

const signatureOf = (entries: SharedEntry[], name: string) => {
  const entry = fileOf(entries, name);
  return entry ? `${entry.size}:${entry.modified}` : null;
};

const close = (key: string) => {
  const folder = folders.get(key);
  if (!folder || folder.waiters.size || folder.followers.size || folder.readers.size) return;
  folders.delete(key);
  folder.stop();
  folder.watch.close();
};

const settle = (key: string, entries: SharedEntry[]) => {
  const folder = folders.get(key);
  if (!folder) return;
  const ready = [...folder.waiters].filter((waiter) => fileOf(entries, waiter.name));
  for (const waiter of ready) folder.waiters.delete(waiter);
  const changed = [...folder.followers].filter((follower) => {
    const before = follower.seen;
    follower.seen = signatureOf(entries, follower.name);
    return before !== undefined && follower.seen !== null && follower.seen !== before;
  });
  const readers = [...folder.readers];
  close(key);
  for (const waiter of ready) waiter.arrive();
  for (const follower of changed) follower.changed();
  for (const reader of readers) reader.listed(entryOf(entries, reader.name));
};

const open = ({ key, folder, profile }: Spot): Folder => {
  const watch = new SharedWatch(() => profile);
  const stop = $effect.root(() => {
    $effect(() => {
      const entries = watch.entries;
      if (entries) untrack(() => settle(key, entries));
    });
  });
  const opened = { watch, waiters: new Set<Waiter>(), followers: new Set<Follower>(), readers: new Set<Reader>(), stop };
  folders.set(key, opened);
  watch.connect();
  watch.watch(folder);
  return opened;
};

const locate = (url: string): Spot | null => {
  const profile = backend.profileOf(url);
  const path = relativeFromUrl(url, profile);
  if (!path) return null;
  const folder = parentPath(path);
  return { key: `${profile?.id ?? ""}|${folder}`, folder, name: fileNameOf(path), profile };
};

type Watching = "waiters" | "followers" | "readers";
type Watcher<K extends Watching> = Folder[K] extends Set<infer Member> ? Member : never;

const join = <K extends Watching>(
  url: string,
  group: K,
  watcherOf: (name: string, entries: SharedEntry[] | null) => Watcher<K>,
): (() => void) => {
  const spot = locate(url);
  if (!spot) return () => undefined;
  const folder = folders.get(spot.key) ?? open(spot);
  const members = folder[group] as Set<Watcher<K>>;
  const watcher = watcherOf(spot.name, untrack(() => folder.watch.entries));
  members.add(watcher);
  return () => {
    members.delete(watcher);
    if (folders.get(spot.key) === folder) close(spot.key);
  };
};

export const awaitSharedFile = (url: string, arrive: () => void) => join(url, "waiters", (name) => ({ name, arrive }));

export const followSharedFile = (url: string, changed: () => void) =>
  join(url, "followers", (name, entries) => ({ name, seen: entries ? signatureOf(entries, name) : undefined, changed }));

export const readSharedFile = (url: string, listed: Reader["listed"]) =>
  join(url, "readers", (name, entries) => {
    if (entries) listed(entryOf(entries, name));
    return { name, listed };
  });
