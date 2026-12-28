import type Hls from "hls.js/light";
import { fromAction } from "svelte/attachments";
import { needsConversion } from "$lib/data/mediaFormats";
import { serverSettings } from "$lib/data/serverSettings.svelte";
import { servedPath, withQuery } from "$lib/data/url";
import { backend, servedBy } from "./backend.svelte";
import { loadFileInfo } from "./fileInfo";
import { fetchFile, holdServed, type FileFailure, type SourceOptions } from "./mediaSource";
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

const UNPLAYABLE = 415;

const streamable = (url: string) => servedBy(url, backend.profileOf(url)) && mediaConverted(url) !== false;

/** Why a file does not play; only a server that converts tells a damaged one from an unknown one. */
const failureOf = (url: string): FileFailure => (mediaConverted(url) ? "damaged" : "unsupported");

/** Whether the server has to turn this file into something the webview plays. */
export const converted = (url: string): boolean => streamable(url) && needsConversion(servedPath(url));

const streamed = (node: HTMLMediaElement, { url, onerror }: SourceOptions, resume: Resume | null) => {
  const profile = backend.profileOf(url);
  const closing = new AbortController();
  let player: Hls | null = null;
  let segments: string | null = null;
  let recovered = false;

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
      startPosition: resume?.at ?? -1,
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
    hls.on(Events.ERROR, (_event, { fatal, type, response }) => {
      if (!fatal) return;
      if (type === ErrorTypes.MEDIA_ERROR && !recovered) {
        recovered = true;
        hls.recoverMediaError();
      } else onerror?.(response?.code === UNPLAYABLE ? "unsupported" : "damaged");
    });
    hls.attachMedia(node);
    const load = () => hls.loadSource(withQuery(url, STREAM_PARAM, 1));
    if (node.preload === "none" && !resume) node.addEventListener("play", load, { once: true, signal: closing.signal });
    else load();
    if (resume?.playing) void node.play().catch(() => undefined);
  };

  void open().catch(() => onerror?.("unsupported"));

  return {
    destroy() {
      closing.abort();
      player?.destroy();
      if (segments) void fetchFile(segments, { method: "DELETE" }).catch(() => undefined);
    },
  };
};

const holdPlayed = (node: HTMLMediaElement, options: SourceOptions) => {
  let shown = options;
  let streaming = false;
  let source: { destroy: () => void } | null = null;

  const play = (resume: Resume | null = null) => {
    const current = shown;
    source = streaming ? streamed(node, current, resume) : holdServed(node, current);
  };

  const convert = () => {
    if (streaming || !streamable(shown.url)) return false;
    streaming = true;
    const resume = { at: node.currentTime, playing: !node.paused };
    source?.destroy();
    play(resume);
    return true;
  };

  const start = () => {
    streaming = converted(shown.url);
    play();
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
    const url = shown.url;
    const info = streamable(url) ? await loadFileInfo(url).catch(() => null) : null;
    if (url === shown.url && info?.media?.audio?.common === false) convert();
  };

  node.addEventListener("error", onFailure);
  node.addEventListener("loadedmetadata", onMetadata);
  start();

  return {
    update(next: SourceOptions) {
      const moved = next.url !== shown.url;
      shown = next;
      if (!moved) return;
      source?.destroy();
      start();
    },
    destroy() {
      node.removeEventListener("error", onFailure);
      node.removeEventListener("loadedmetadata", onMetadata);
      source?.destroy();
    },
  };
};

/** Plays a served file as it is, or converted by the server when the webview cannot. */
export const playedSrc = (options: () => SourceOptions) => fromAction(holdPlayed, options);
