import { getContext, setContext } from "svelte";
import { blobBase64 } from "$lib/data/base64";
import { sizedImage } from "$lib/services/imageSize";
import { fetchFile } from "$lib/services/mediaSource";

export interface NowPlayingTrack {
  title: string;
  artist: string;
  artwork: string | null;
  duration: number;
  position: number;
  rate: number;
  playing: boolean;
  previous: boolean;
  next: boolean;
}

export type NowPlayingAction = "play" | "pause" | "seek" | "skip" | "previous" | "next" | "stop" | "reveal";

export interface NowPlayingControls {
  play: () => void;
  pause: () => void;
  seek: (seconds: number) => void;
  skip: (seconds: number) => void;
  previous: () => void;
  next: () => void;
  stop: () => void;
  reveal: () => void;
}

const MEDIA_SOURCE = Symbol("media-source");

export const provideMediaSource = (reveal: () => void) => setContext(MEDIA_SOURCE, reveal);

export const mediaSource = (): (() => void) | null => getContext<(() => void) | undefined>(MEDIA_SOURCE) ?? null;

interface NowPlayingEvent {
  action: NowPlayingAction;
  seconds?: number;
}

interface Sink {
  show: (track: NowPlayingTrack, artwork: Blob | null) => void;
  clear: () => void;
}

interface AndroidMedia {
  show: (state: string) => void;
  clear: () => void;
}

const RELEASE_GRACE_MS = 1500;
const ARTWORK_PIXELS = 512;
const SKIP_SECONDS = 10;
const PLAYING_CHANNEL = "cconnect.playing";

const encoded = new WeakMap<Blob, Promise<string>>();

const base64Of = (blob: Blob): Promise<string> => {
  let pending = encoded.get(blob);
  if (!pending) encoded.set(blob, (pending = blobBase64(blob)));
  return pending;
};

const wireOf = async (track: NowPlayingTrack, artwork: Blob | null) => ({
  ...track,
  artwork: artwork ? await base64Of(artwork) : null,
  artworkType: artwork?.type ?? null,
});

const webSink = (act: (event: NowPlayingEvent) => void): Sink => {
  const session = navigator.mediaSession;
  let artworkUrl: string | null = null;
  let shownArtwork: Blob | null = null;
  const handle = (action: MediaSessionAction, handler: MediaSessionActionHandler | null) => {
    try {
      session.setActionHandler(action, handler);
    } catch {
      return;
    }
  };
  const forget = () => {
    if (artworkUrl) URL.revokeObjectURL(artworkUrl);
    artworkUrl = null;
    shownArtwork = null;
  };
  return {
    show(track, artwork) {
      if (artwork !== shownArtwork) {
        forget();
        shownArtwork = artwork;
        artworkUrl = artwork ? URL.createObjectURL(artwork) : null;
      }
      session.metadata = new MediaMetadata({
        title: track.title,
        artist: track.artist,
        artwork: artworkUrl && artwork ? [{ src: artworkUrl, type: artwork.type }] : [],
      });
      session.playbackState = track.playing ? "playing" : "paused";
      if (track.duration > 0) {
        session.setPositionState({ duration: track.duration, position: Math.min(track.position, track.duration), playbackRate: track.rate });
      }
      handle("play", () => act({ action: "play" }));
      handle("pause", () => act({ action: "pause" }));
      handle("stop", () => act({ action: "stop" }));
      handle("seekto", (details) => act({ action: "seek", seconds: details.seekTime ?? 0 }));
      handle("seekbackward", (details) => act({ action: "skip", seconds: -(details.seekOffset ?? SKIP_SECONDS) }));
      handle("seekforward", (details) => act({ action: "skip", seconds: details.seekOffset ?? SKIP_SECONDS }));
      handle("previoustrack", track.previous ? () => act({ action: "previous" }) : null);
      handle("nexttrack", track.next ? () => act({ action: "next" }) : null);
    },
    clear() {
      session.metadata = null;
      session.playbackState = "none";
      for (const action of ["play", "pause", "stop", "seekto", "seekbackward", "seekforward", "previoustrack", "nexttrack"] as const) {
        handle(action, null);
      }
      forget();
    },
  };
};

const androidSink = (bridge: AndroidMedia, act: (event: NowPlayingEvent) => void): Sink => {
  (window as unknown as { __cconnectMedia?: (event: NowPlayingEvent) => void }).__cconnectMedia = act;
  return {
    show: (track, artwork) => void wireOf(track, artwork).then((wire) => bridge.show(JSON.stringify(wire))),
    clear: () => bridge.clear(),
  };
};

const sinkFor = (act: (event: NowPlayingEvent) => void): Sink | null => {
  const android = (window as unknown as { AndroidMedia?: AndroidMedia }).AndroidMedia;
  if (android) return androidSink(android, act);
  return "mediaSession" in navigator ? webSink(act) : null;
};

class NowPlaying {
  #owner: object | null = null;
  #controls: NowPlayingControls | null = null;
  #track: NowPlayingTrack | null = null;
  #artwork: { url: string; blob: Promise<Blob | null> } | null = null;
  #ending: ReturnType<typeof setTimeout> | null = null;
  #shown = 0;
  #sink: Sink | null | undefined;
  readonly #windows = new BroadcastChannel(PLAYING_CHANNEL);

  constructor() {
    this.#windows.onmessage = () => this.#controls?.pause();
  }

  #target(): Sink | null {
    if (this.#sink === undefined) this.#sink = sinkFor((event) => this.act(event.action, event.seconds));
    return this.#sink;
  }

  #artworkOf(url: string | null): Promise<Blob | null> {
    if (!url) return Promise.resolve(null);
    if (this.#artwork?.url !== url) {
      const blob = fetchFile(sizedImage(url, ARTWORK_PIXELS))
        .then((response) => (response.ok ? response.blob() : null))
        .catch(() => null);
      this.#artwork = { url, blob };
    }
    return this.#artwork.blob;
  }

  #stopEnding() {
    if (this.#ending !== null) clearTimeout(this.#ending);
    this.#ending = null;
  }

  async #show() {
    const sink = this.#target();
    const track = this.#track;
    if (!sink || !track) return;
    const shown = ++this.#shown;
    const artwork = await this.#artworkOf(track.artwork);
    if (shown === this.#shown && this.#track === track) sink.show(track, artwork);
  }

  #end() {
    this.#stopEnding();
    this.#owner = null;
    this.#controls = null;
    this.#track = null;
    this.#shown += 1;
    this.#target()?.clear();
  }

  report(owner: object, track: NowPlayingTrack, controls: NowPlayingControls) {
    const taken = owner !== this.#owner;
    if (taken && !track.playing) return;
    if (track.playing && (taken || !this.#track?.playing)) this.#windows.postMessage(null);
    this.#stopEnding();
    if (taken) this.#controls?.pause();
    this.#owner = owner;
    this.#controls = controls;
    this.#track = track;
    void this.#show();
  }

  release(owner: object) {
    if (owner !== this.#owner || !this.#track) return;
    this.#controls = null;
    this.#track = { ...this.#track, playing: false };
    void this.#show();
    this.#stopEnding();
    this.#ending = setTimeout(() => this.#end(), RELEASE_GRACE_MS);
  }

  act(action: NowPlayingAction, seconds = 0) {
    const controls = this.#controls;
    if (!controls) return;
    if (action === "seek") controls.seek(seconds);
    else if (action === "skip") controls.skip(seconds);
    else controls[action]();
    if (action === "stop") this.#end();
  }
}

export const nowPlaying = new NowPlaying();
