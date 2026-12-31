import { mount, unmount, untrack } from "svelte";
import { SvelteMap } from "svelte/reactivity";
import { MILLIS_PER_SECOND } from "$lib/data/time";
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
  barWidth: number;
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

export interface Playlist {
  id: string;
  tracks: Track[];
  home: MediaHome | null;
}

export interface PlaylistSpot {
  playlist: Playlist;
  at: number;
}

interface MediaTabs {
  open: () => string[];
  shown: () => string[];
}

const PARKED_DECKS = 4;
const STILL_CLASS = "size-full object-contain";

const decks = new Map<string, MediaDeck>();
const positions = new Map<string, number>();
const reached = new SvelteMap<string, number>();
const backstage = document.createElement("div");
let latest: Playlist | null = null;
let loud = $state.raw<MediaDeck | null>(null);
let mediaTabs: MediaTabs = { open: () => [], shown: () => [] };

backstage.hidden = true;

const playsBehind = (tabId: string) => mediaTabs.open().includes(tabId) && !mediaTabs.shown().includes(tabId);

const keyOf = (file: string, kind: MediaKind, spot: PlaylistSpot | null) =>
  [kind, file, ...(spot ? [spot.at, spot.playlist.id] : [])].join("\n");

export class MediaDeck {
  readonly file: string;
  readonly kind: MediaKind;
  readonly spot: PlaylistSpot | null;
  readonly key: string;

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
    seek: (seconds) => this.seek(seconds),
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
  #timer = 0;
  #frame = 0;

  constructor(file: string, kind: MediaKind, spot: PlaylistSpot | null) {
    this.file = file;
    this.kind = kind;
    this.spot = spot;
    this.key = keyOf(file, kind, spot);
    this.current = positions.get(this.key) ?? 0;
    this.#host.className = "contents";
  }

  get held() {
    return this.#players > 0;
  }

  get duration() {
    return Number.isFinite(this.length) && this.length > 0 ? this.length : (this.about?.duration ?? 0);
  }

  get #position() {
    return this.media?.currentTime ?? this.current;
  }

  get #nextShown() {
    const pixel = this.duration / ((this.leader?.barWidth ?? 0) * window.devicePixelRatio) || Infinity;
    return Math.min(this.current + pixel, Math.round(this.current) + 0.5);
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
    this.seek(0);
    this.#cued = true;
    this.report();
    if (this.ready) this.play();
  }

  seek(seconds: number) {
    this.current = seconds;
    if (this.media && this.media.currentTime !== seconds) this.media.currentTime = seconds;
  }

  skip(seconds: number) {
    const target = this.#position + seconds;
    this.seek(Math.min(Math.max(target, 0), this.duration || target));
  }

  tick() {
    this.#rest();
    const { media } = this;
    if (!media) return;
    const position = media.currentTime;
    if (media.paused || position < this.current || position >= this.#nextShown) this.current = position;
    if (media.paused || !this.leader) return;
    const wait = ((this.#nextShown - position) / this.rate) * MILLIS_PER_SECOND;
    this.#timer = window.setTimeout(() => (this.#frame = requestAnimationFrame(() => this.tick())), wait);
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
    const { duration, rate, kind } = this;
    const steps = { previous: !!previous, next: !!next };
    const track = { title, artist, artwork, duration, position: this.#position, rate, playing: this.#cued || !this.paused, video: kind === "video", ...steps };
    nowPlaying.report(this, track, this.#controls);
  }

  close() {
    const ended = this.media?.ended ?? true;
    if (this.started && !ended) positions.set(this.key, this.#position);
    else if (this.started) positions.delete(this.key);
    nowPlaying.release(this);
    this.#rest();
    if (this.#body) void unmount(this.#body);
    this.#body = null;
    this.#host.remove();
  }

  #rest() {
    clearTimeout(this.#timer);
    cancelAnimationFrame(this.#frame);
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
    latest = this.spot?.playlist ?? null;
    if (this.spot) reached.set(this.spot.playlist.id, this.spot.at);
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

const shut = (deck: MediaDeck) => {
  decks.delete(deck.key);
  if (loud === deck) loud = null;
  deck.close();
};

const park = (deck: MediaDeck) => {
  if (decks.get(deck.key) !== deck) return;
  if (!deck.started || deck.media?.ended) {
    shut(deck);
    return;
  }
  decks.delete(deck.key);
  decks.set(deck.key, deck);
  const parked = [...decks.values()].filter((other) => !other.held && other.started && other.paused);
  for (const old of parked.slice(0, -PARKED_DECKS)) shut(old);
};

const spotInLatest = (file: string): PlaylistSpot | null => {
  if (!latest) return null;
  const { tracks } = latest;
  const from = reachedIn(latest);
  const ahead = tracks.findIndex((_track, step) => plainUrl(tracks[(from + step) % tracks.length].url) === file);
  return ahead < 0 ? null : { playlist: latest, at: (from + ahead) % tracks.length };
};

export const deckOf = (url: string, kind: MediaKind, spot?: PlaylistSpot | null): MediaDeck => {
  const file = plainUrl(url);
  const place = spot === undefined && kind === "audio" ? untrack(() => spotInLatest(file)) : (spot ?? null);
  const key = keyOf(file, kind, place);
  const deck = decks.get(key) ?? new MediaDeck(file, kind, place);
  decks.set(key, deck);
  return deck;
};

export const pauseMedia = (url: string) => {
  const file = plainUrl(url);
  for (const deck of decks.values()) if (deck.file === file) deck.pause();
};

export const reachedIn = (playlist: Playlist): number => reached.get(playlist.id) ?? 0;

export const continueWith = (playlist: Playlist | null) => {
  latest = playlist;
};

export const playTrack = (playlist: Playlist, at: number) => {
  const { url, title, duration } = playlist.tracks[at];
  const deck = deckOf(url, "audio", { playlist, at });
  deck.home = playlist.home;
  deck.about = { title, artist: "", artwork: audioCoverOf(url) ?? null, duration, ...stepsOf(playlist, at) };
  deck.cue();
};

export const stepsOf = (playlist: Playlist, at: number): DeckSteps => ({
  previous: at > 0 ? () => playTrack(playlist, at - 1) : null,
  next: at < playlist.tracks.length - 1 ? () => playTrack(playlist, at + 1) : null,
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
