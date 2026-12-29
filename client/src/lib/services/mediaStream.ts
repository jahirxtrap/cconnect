import type Hls from "hls.js/light";
import { fromAction } from "svelte/attachments";
import { needsConversion } from "$lib/data/mediaFormats";
import { serverSettings } from "$lib/data/serverSettings.svelte";
import { servedPath, withQuery } from "$lib/data/url";
import { backend, servedBy } from "./backend.svelte";
import { loadFileInfo } from "./fileInfo";
import { fetchFile, holdMedia, servedVersion, type FileFailure, type SourceOptions } from "./mediaSource";
import { fileHeaders } from "./projectFilesApi";
import { mediaConverted } from "./sharedApi";

const STREAM_PARAM = "stream";
const SEGMENT_NAME = /\/\d+\.ts$/;
const BUFFER_SECONDS = 20;
const SEGMENT_WAIT_MS = 60_000;
const RETRY = { maxNumRetry: 2, retryDelayMs: 1000, maxRetryDelayMs: 4000 };
const LOAD_POLICY = {
  default: { maxTimeToFirstByteMs: SEGMENT_WAIT_MS, maxLoadTimeMs: SEGMENT_WAIT_MS * 2, timeoutRetry: RETRY, errorRetry: RETRY },
};

interface Resume {
  at: number;
  playing: boolean;
}

interface PlayedOptions extends SourceOptions {
  eager: boolean;
  checks: number;
  onrenewed: () => void;
}

interface PlayedSource {
  version: () => string | null;
  load?: () => void;
  destroy: () => void;
}

const CLOSED = 404;
const UNPLAYABLE = 415;

const streamable = (url: string) => servedBy(url, backend.profileOf(url)) && mediaConverted(url) !== false;

/** Why a file does not play; only a server that converts tells a damaged one from an unknown one. */
const failureOf = (url: string): FileFailure => (mediaConverted(url) ? "damaged" : "unsupported");

/** Whether the server has to turn this file into something the webview plays. */
export const converted = (url: string): boolean => streamable(url) && needsConversion(servedPath(url));

const streamed = (node: HTMLMediaElement, { url, eager, onerror }: PlayedOptions, resume: Resume, expired: () => void): PlayedSource => {
  const profile = backend.profileOf(url);
  const closing = new AbortController();
  let player: Hls | null = null;
  let segments: string | null = null;
  let version: string | null = null;
  let recovered = false;
  let fed = false;
  let wanted = eager || resume.playing;
  let begin: (() => void) | null = null;

  const load = () => {
    wanted = true;
    begin?.();
    begin = null;
  };

  const open = async () => {
    const [{ default: Player, ErrorTypes, Events }, capabilities] = await Promise.all([
      import("hls.js/light"),
      serverSettings.settledCapabilitiesFor(profile),
    ]);
    if (closing.signal.aborted) return;
    if (!Player.isSupported() || capabilities?.mediaStreams === false) {
      onerror?.("unsupported");
      return;
    }
    const hls = new Player({
      enableWorker: false,
      startPosition: resume.at,
      maxBufferLength: BUFFER_SECONDS,
      backBufferLength: BUFFER_SECONDS,
      manifestLoadPolicy: LOAD_POLICY,
      playlistLoadPolicy: LOAD_POLICY,
      fragLoadPolicy: LOAD_POLICY,
      xhrSetup: (request, target) => {
        request.open("GET", target, true);
        for (const [name, value] of Object.entries(fileHeaders(target, profile))) request.setRequestHeader(name, value);
      },
    });
    player = hls;
    hls.on(Events.LEVEL_LOADED, (_event, { details }) => {
      segments = details.fragments[0]?.url.replace(SEGMENT_NAME, "") ?? null;
    });
    hls.on(Events.FRAG_LOADED, () => (fed = true));
    hls.on(Events.ERROR, (_event, { fatal, type, response }) => {
      if (!fatal) return;
      if (type === ErrorTypes.MEDIA_ERROR && !recovered) {
        recovered = true;
        hls.recoverMediaError();
      } else if (response?.code === CLOSED && fed) expired();
      else onerror?.(response?.code === UNPLAYABLE ? "unsupported" : "damaged");
    });
    hls.attachMedia(node);
    begin = () => {
      hls.loadSource(withQuery(url, STREAM_PARAM, 1));
      void servedVersion(url).then((found) => (version = found));
    };
    if (wanted || !node.paused) load();
    else node.addEventListener("play", load, { once: true, signal: closing.signal });
    if (resume.playing) void node.play().catch(() => undefined);
  };

  void open().catch(() => onerror?.("unsupported"));

  return {
    load,
    version: () => version,
    destroy() {
      closing.abort();
      player?.destroy();
      if (segments) void fetchFile(segments, { method: "DELETE" }).catch(() => undefined);
    },
  };
};

const holdPlayed = (node: HTMLMediaElement, options: PlayedOptions) => {
  let shown = options;
  let streaming = false;
  let source: PlayedSource | null = null;

  const play = (resume: Resume) => {
    source?.destroy();
    source = streaming ? streamed(node, shown, resume, restart) : holdMedia(node, shown);
  };

  const restart = () => play({ at: node.currentTime, playing: !node.paused });

  const convert = () => {
    if (streaming || !streamable(shown.url)) return false;
    streaming = true;
    restart();
    return true;
  };

  const start = (at: number) => {
    streaming = converted(shown.url);
    play({ at, playing: false });
  };

  const recheck = async () => {
    const held = source;
    const known = held?.version();
    if (!known) return;
    const now = await servedVersion(shown.url);
    if (held !== source || !now || now === known) return;
    node.pause();
    shown.onrenewed();
    start(0);
  };

  const onFailure = () => {
    if (!streaming && !convert()) shown.onerror?.(failureOf(shown.url));
  };

  const onMetadata = async () => {
    if (streaming || !(node instanceof HTMLVideoElement)) return;
    if (!node.videoWidth) {
      convert();
      return;
    }
    const held = source;
    const info = streamable(shown.url) ? await loadFileInfo(shown.url).catch(() => null) : null;
    if (held === source && info?.media?.audio?.common === false) convert();
  };

  node.addEventListener("error", onFailure);
  node.addEventListener("loadedmetadata", onMetadata);
  start(node.currentTime);

  return {
    update(next: PlayedOptions) {
      const { eager, checks } = shown;
      shown = next;
      if (next.eager && !eager) source?.load?.();
      if (next.checks !== checks) void recheck();
    },
    destroy() {
      node.removeEventListener("error", onFailure);
      node.removeEventListener("loadedmetadata", onMetadata);
      source?.destroy();
      source = null;
    },
  };
};

/** Plays a served file as it is, or converted by the server when the webview cannot. */
export const playedSrc = (options: () => PlayedOptions) => fromAction(holdPlayed, options);
