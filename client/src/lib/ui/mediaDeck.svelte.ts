import { mount, unmount } from "svelte";
import { plainUrl } from "$lib/data/url";
import { nowPlaying } from "$lib/platform/nowPlaying";
import type { FileFailure } from "$lib/services/mediaSource";
import MediaElement from "./MediaElement.svelte";
import { frameOf } from "./videoFrame";

export type MediaKind = "video" | "audio";

export interface DeckHolder {
  seat: HTMLElement | null;
  ended: () => void;
  sought: () => void;
}

const PARKED_DECKS = 4;
const STILL_CLASS = "size-full object-contain";

const decks = new Map<string, MediaDeck>();
const positions = new Map<string, number>();
const turns = new Map<string, number>();
let turn = $state(0);

export class MediaDeck {
  readonly file: string;
  readonly kind: MediaKind;

  media = $state<HTMLMediaElement | null>(null);
  leader = $state.raw<DeckHolder | null>(null);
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
  #body: Record<string, unknown> | null = null;
  #holders: DeckHolder[] = [];
  #players = 0;
  #fetched = false;

  constructor(file: string, kind: MediaKind) {
    this.file = file;
    this.kind = kind;
    this.current = positions.get(file) ?? 0;
    this.#host.className = "contents";
  }

  get held() {
    return this.#players > 0;
  }

  open(): () => void {
    this.#players += 1;
    this.#body ??= mount(MediaElement, { target: this.#host, props: { deck: this } });
    return () => {
      this.#players -= 1;
      queueMicrotask(() => this.#settle());
    };
  }

  join(holder: DeckHolder, front: boolean): () => void {
    if (front) this.#holders.push(holder);
    else this.#holders.unshift(holder);
    this.#arrange();
    return () => {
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
    void this.media?.play().catch(() => undefined);
  }

  pause() {
    this.media?.pause();
  }

  restart() {
    this.current = 0;
    this.play();
  }

  played() {
    this.started = true;
    this.waiting = false;
    turns.set(this.file, (turn += 1));
    this.#fill();
  }

  sought() {
    this.started = true;
    this.leader?.sought();
    this.#fill();
  }

  loaded() {
    this.ready = true;
    this.proven = true;
    this.failure = null;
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
  }

  close() {
    const ended = this.media?.ended ?? true;
    if (this.started && !ended) positions.set(this.file, this.current);
    else if (this.started) positions.delete(this.file);
    if (this.#body) void unmount(this.#body);
    this.#body = null;
    this.#host.remove();
  }

  #still(): HTMLCanvasElement[] {
    const still = this.started && this.media instanceof HTMLVideoElement ? frameOf(this.media) : null;
    if (still) still.className = STILL_CLASS;
    return still ? [still] : [];
  }

  #arrange() {
    this.leader = this.#holders.at(-1) ?? null;
    const seat = this.leader?.seat;
    if (!seat) return;
    const left = this.#host.parentElement;
    if (left !== seat) {
      const still = left ? this.#still() : [];
      seat.replaceChildren(this.#host);
      left?.replaceChildren(...still);
    }
    this.#fill();
  }

  #fill() {
    for (const { seat } of this.#holders) if (seat && !seat.hasChildNodes()) seat.replaceChildren(...this.#still());
  }

  #settle() {
    if (this.leader) return;
    this.pause();
    nowPlaying.release(this);
    if (!this.held) park(this);
  }
}

const keyOf = (file: string, kind: MediaKind) => `${kind}:${file}`;

const shut = (deck: MediaDeck) => {
  decks.delete(keyOf(deck.file, deck.kind));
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
  const parked = [...decks.values()].filter((other) => !other.held && other.started);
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
