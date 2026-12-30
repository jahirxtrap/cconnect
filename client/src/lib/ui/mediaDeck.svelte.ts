import { mount, unmount, untrack } from "svelte";
import { plainUrl } from "$lib/data/url";
import { nowPlaying, type MediaHome, type NowPlayingControls } from "$lib/platform/nowPlaying";
import type { FileFailure } from "$lib/services/mediaSource";
import { audioCoverOf } from "$lib/services/sharedApi";
import MediaElement from "./MediaElement.svelte";
import { frameOf } from "./videoFrame";

export type MediaKind = "video" | "audio";

export interface DeckHolder {
  seat: HTMLElement | null;
  home: MediaHome | null;
  ended: (() => void) | null;
}

export interface DeckSteps {
  previous: (() => void) | null;
  next: (() => void) | null;
}

export interface DeckAbout extends DeckSteps {
  title: string;
  artist: string;
  artwork: string | null;
  duration: number;
}

export interface Track {
  url: string;
  title: string;
  duration: number;
}

interface MediaTabs {
  open: () => string[];
  shown: () => string[];
}

const PARKED_DECKS = 4;
const STILL_CLASS = "size-full object-contain";

const decks = new Map<string, MediaDeck>();
const positions = new Map<string, number>();
const turns = new Map<string, number>();
const backstage = document.createElement("div");
let turn = $state(0);
let loud = $state.raw<MediaDeck | null>(null);
let mediaTabs: MediaTabs = { open: () => [], shown: () => [] };

backstage.hidden = true;

const playsBehind = (tabId: string) => mediaTabs.open().includes(tabId) && !mediaTabs.shown().includes(tabId);

export class MediaDeck {
  readonly file: string;
  readonly kind: MediaKind;

  media = $state<HTMLMediaElement | null>(null);
  leader = $state.raw<DeckHolder | null>(null);
  home = $state.raw<MediaHome | null>(null);
  about = $state.raw<DeckAbout | null>(null);
  eager = $state(false);
  checks = $state(0);
  paused = $state(true);
  current = $state(0);
  length = $state(Number.NaN);
  ranges = $state<{ start: number; end: number }[]>([]);
  rate = $state(1);
  waiting = $state(false);
  ready = $state(false);
  proven = $state(false);
  started = $state(false);
  failure = $state<FileFailure | null>(null);

  readonly #host = document.createElement("div");
  readonly #controls: NowPlayingControls = {
    play: () => this.play(),
    pause: () => this.pause(),
    seek: (seconds) => (this.current = seconds),
    skip: (seconds) => this.skip(seconds),
    previous: () => this.about?.previous?.(),
    next: () => this.about?.next?.(),
    stop: () => this.pause(),
    reveal: () => this.home?.reveal(),
  };
  #body: Record<string, unknown> | null = null;
  #holders: DeckHolder[] = [];
  #left: DeckHolder | null = null;
  #players = 0;
  #fetched = false;
  #cued = false;

  constructor(file: string, kind: MediaKind) {
    this.file = file;
    this.kind = kind;
    this.current = positions.get(file) ?? 0;
    this.#host.className = "contents";
  }

  get held() {
    return this.#players > 0;
  }

  get duration() {
    return Number.isFinite(this.length) && this.length > 0 ? this.length : (this.about?.duration ?? 0);
  }

  open(): () => void {
    this.#players += 1;
    this.#mount();
    return () => {
      this.#players -= 1;
      queueMicrotask(() => this.#settle());
    };
  }

  join(holder: DeckHolder, front: boolean): () => void {
    if (!this.#holders.length || holder.home?.tabId) this.home = holder.home;
    if (front) this.#holders.push(holder);
    else this.#holders.unshift(holder);
    this.#arrange();
    return () => {
      this.#left = holder;
      this.#holders = this.#holders.filter((other) => other !== holder);
      this.#arrange();
      queueMicrotask(() => this.#settle());
    };
  }

  lead(holder: DeckHolder) {
    this.#holders = [...this.#holders.filter((other) => other !== holder), holder];
    this.#arrange();
  }

  play() {
    void this.media?.play().catch(() => this.#uncue());
  }

  pause() {
    this.#uncue();
    this.media?.pause();
  }

  stop() {
    this.pause();
    nowPlaying.release(this);
    if (!this.held) park(this);
  }

  cue() {
    this.eager = true;
    this.#mount();
    this.#turn();
    this.current = 0;
    this.#cued = true;
    this.report();
    if (this.ready) this.play();
  }

  skip(seconds: number) {
    this.current = Math.min(Math.max(this.current + seconds, 0), this.duration || this.current + seconds);
  }

  played() {
    this.#cued = false;
    this.started = true;
    this.waiting = false;
    loud = this;
    this.#turn();
    this.#fill();
  }

  sought() {
    this.started = true;
    this.report();
    this.#fill();
  }

  loaded() {
    this.ready = true;
    this.proven = true;
    this.failure = null;
    if (this.#cued) this.play();
  }

  ended() {
    (this.leader?.ended ?? this.about?.next)?.();
    queueMicrotask(() => this.#settle());
  }

  renew() {
    this.started = false;
    this.ready = false;
    this.current = 0;
  }

  fetched() {
    this.#fetched = true;
  }

  idled() {
    if (!this.#fetched) this.proven = true;
  }

  refuse(failure: FileFailure) {
    this.proven = true;
    this.failure = failure;
    this.#uncue();
  }

  report() {
    if (!this.about) return;
    const { title, artist, artwork, previous, next } = this.about;
    const { duration, current: position, rate, kind } = this;
    const steps = { previous: !!previous, next: !!next };
    const track = { title, artist, artwork, duration, position, rate, playing: this.#cued || !this.paused, video: kind === "video", ...steps };
    nowPlaying.report(this, track, this.#controls);
  }

  close() {
    const ended = this.media?.ended ?? true;
    if (this.started && !ended) positions.set(this.file, this.current);
    else if (this.started) positions.delete(this.file);
    nowPlaying.release(this);
    if (this.#body) void unmount(this.#body);
    this.#body = null;
    this.#host.remove();
  }

  #uncue() {
    if (!this.#cued) return;
    this.#cued = false;
    this.report();
  }

  #mount() {
    this.#body ??= mount(MediaElement, { target: this.#host, props: { deck: this } });
  }

  #turn() {
    turns.set(this.file, (turn += 1));
  }

  #still(): HTMLCanvasElement[] {
    const still = this.started && this.media instanceof HTMLVideoElement ? frameOf(this.media) : null;
    if (still) still.className = STILL_CLASS;
    return still ? [still] : [];
  }

  #arrange() {
    this.leader = this.#holders.at(-1) ?? null;
    const left = this.#host.parentElement;
    if (!this.leader && left) {
      if (!backstage.isConnected) document.body.append(backstage);
      backstage.append(this.#host);
    }
    const seat = this.leader?.seat;
    if (!seat) return;
    if (left !== seat) {
      const still = left && left !== backstage ? this.#still() : [];
      seat.replaceChildren(this.#host);
      if (still.length) left?.replaceChildren(...still);
    }
    this.#fill();
  }

  #fill() {
    for (const { seat } of this.#holders) if (seat && !seat.hasChildNodes()) seat.replaceChildren(...this.#still());
  }

  #settle() {
    if (this.leader) return;
    const tabId = this.#left?.home?.tabId;
    if ((this.#cued || !this.paused) && tabId && playsBehind(tabId)) return;
    this.stop();
  }
}

const keyOf = (file: string, kind: MediaKind) => `${kind}:${file}`;

const shut = (deck: MediaDeck) => {
  decks.delete(keyOf(deck.file, deck.kind));
  if (loud === deck) loud = null;
  deck.close();
};

const park = (deck: MediaDeck) => {
  const key = keyOf(deck.file, deck.kind);
  if (decks.get(key) !== deck) return;
  if (!deck.started || deck.media?.ended) {
    shut(deck);
    return;
  }
  decks.delete(key);
  decks.set(key, deck);
  const parked = [...decks.values()].filter((other) => !other.held && other.started && other.paused);
  for (const old of parked.slice(0, -PARKED_DECKS)) shut(old);
};

export const deckOf = (url: string, kind: MediaKind): MediaDeck => {
  const file = plainUrl(url);
  const key = keyOf(file, kind);
  const deck = decks.get(key) ?? new MediaDeck(file, kind);
  decks.set(key, deck);
  return deck;
};

export const pauseMedia = (url: string) => {
  const file = plainUrl(url);
  for (const deck of decks.values()) if (deck.file === file) deck.pause();
};

export const lastPlayed = (urls: string[]): number => {
  const played = turn ? urls.map((url) => turns.get(plainUrl(url)) ?? 0) : [];
  return Math.max(0, played.indexOf(Math.max(...played)));
};

export const playTrack = (tracks: Track[], at: number, home: MediaHome | null) => {
  const { url, title, duration } = tracks[at];
  const deck = deckOf(url, "audio");
  deck.home = home;
  deck.about = { title, artist: "", artwork: audioCoverOf(url) ?? null, duration, ...stepsOf(tracks, at, home) };
  deck.cue();
};

export const stepsOf = (tracks: Track[], at: number, home: MediaHome | null): DeckSteps => ({
  previous: at > 0 ? () => playTrack(tracks, at - 1, home) : null,
  next: at < tracks.length - 1 ? () => playTrack(tracks, at + 1, home) : null,
});

export const soundIn = (tabId: string): MediaDeck | null => (loud && !loud.paused && loud.home?.tabId === tabId ? loud : null);

export const followMediaTabs = (tabs: MediaTabs) => {
  mediaTabs = tabs;
  $effect(() => {
    const open = tabs.open();
    untrack(() => {
      for (const deck of [...decks.values()]) if (!deck.leader && deck.home?.tabId && !open.includes(deck.home.tabId)) deck.stop();
    });
  });
};
