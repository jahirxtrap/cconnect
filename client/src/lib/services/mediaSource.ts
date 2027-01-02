import { invoke } from "@tauri-apps/api/core";
import { fromAction } from "svelte/attachments";
import { needsUnpacking } from "$lib/data/mediaFormats";
import { isUnsure, previewKindOf } from "$lib/data/previewKind";
import { serverSettings } from "$lib/data/serverSettings.svelte";
import { servedPath, withQuery } from "$lib/data/url";
import { isTauri } from "$lib/platform";
import { backend, baseUrlOf, servedBy, tokenOf, withToken, type Profile } from "./backend.svelte";
import { coversIn, drawableImage, fitsIn, originalImage, reducedIn, renditionOf } from "./imageSize";
import { isJxl, JXL_HEAD_BYTES, unpackJxl } from "./jxl";
import { firstPage } from "./pdfPages";
import { fileHeaders } from "./projectFilesApi";
import { servedProfileOf } from "./sharedApi";
import { awaitSharedFile, followSharedFile } from "./sharedArrival.svelte";

/** Why a file that is there cannot be shown. */
export type FileFailure = "damaged" | "unsupported" | "large";

export interface SourceOptions {
  url: string;
  borrow?: boolean;
  fallback?: string | null;
  onerror?: (failure: FileFailure) => void;
  onload?: () => void;
}

const reached = (url: string, response: Promise<Response>) =>
  response.catch((error: unknown) => {
    throw error instanceof TypeError ? new UnreachableFile(url) : error;
  });

export const fetchFile = (url: string, init: RequestInit = {}, extra: Record<string, string> = {}) =>
  reached(url, fetch(url, { ...init, cache: "no-cache", headers: { ...fileHeaders(url, backend.profileOf(url)), ...extra } }));

export const readFile = async <T>(url: string, read: (response: Response) => Promise<T>, init: RequestInit = {}): Promise<T> => {
  if (servedBy(url, backend.profileOf(url))) return read(await fetchFile(url, init));
  const served = await serveRemote(url);
  try {
    return await read(await reached(url, fetch(served.src, init)));
  } finally {
    served.close();
  }
};

const NOT_FOUND = 404;
const RANGE_NOT_SATISFIABLE = 416;
const FIRST_BYTE = { Range: "bytes=0-0" };
const FIRST_KILOBYTE = { Range: "bytes=0-1023" };
const VERSION_HEADERS = ["etag", "last-modified"];
const AUTHORIZATION = "Authorization";
const IMAGE_FAILED = "image failed to load";

class MissingFile extends Error {}

class UnreachableFile extends Error {}

export const arrivesLater = (error: unknown) => error instanceof MissingFile || error instanceof UnreachableFile;

export const fetchBlob = (url: string) =>
  readFile(url, async (response) => {
    if (response.status === NOT_FOUND) throw new MissingFile(url);
    if (!response.ok) throw new Error(String(response.status));
    const file = await response.blob();
    if (!file.size) throw new MissingFile(url);
    return file;
  });

const fetchObjectUrl = async (url: string) => URL.createObjectURL(await fetchBlob(url));

const revoke = (url: string) => URL.revokeObjectURL(url);

const probeFile = async (url: string) => {
  const response = await fetchFile(url, {}, FIRST_BYTE);
  void response.body?.cancel();
  if (response.status === NOT_FOUND || response.status === RANGE_NOT_SATISFIABLE) throw new MissingFile(url);
  if (!response.ok) throw new Error(String(response.status));
  return VERSION_HEADERS.map((name) => response.headers.get(name)).find(Boolean) ?? crypto.randomUUID();
};

/** Whether a mark appears where a file begins; a file that cannot be read now counts as having it. */
export const startsAs = async (url: string, mark: string): Promise<boolean> => {
  try {
    const response = await fetchFile(url, {}, FIRST_KILOBYTE);
    return !response.ok || (await response.text()).includes(mark);
  } catch {
    return true;
  }
};

/** Whether the file can be had now, whatever it holds. */
export const isServed = (url: string): Promise<boolean> =>
  probeFile(url).then(
    () => true,
    (error: unknown) => !arrivesLater(error),
  );

const versioned = (url: string, version: string) => withQuery(url, "v", version);

type Freshness = "same" | "changed" | "gone";

const SAME: Promise<Freshness> = Promise.resolve("same");
const WEB_ADDRESS = /^https?:\/\//i;

const versions = new Map<string, string>();

const recheck = (url: string, known: string): Promise<Freshness> =>
  probeFile(url).then(
    (version): Freshness => {
      versions.set(url, version);
      return version === known ? "same" : "changed";
    },
    (error: unknown): Freshness => {
      if (!(error instanceof MissingFile)) return "same";
      versions.delete(url);
      return "gone";
    },
  );

const servedFile = (url: string) => servedProfileOf(url) !== null;

const fileOf = (url: string) => (servedFile(url) ? originalImage(url) : url);

const renditionIn = (url: string) => (servedFile(url) ? renditionOf(url) : null);

const versionOf = async (url: string, fresh: boolean) => {
  const file = fileOf(url);
  const known = fresh ? undefined : versions.get(file);
  if (known) return { version: known, freshness: recheck(file, known) };
  const version = await probeFile(file);
  versions.set(file, version);
  return { version, freshness: SAME };
};

export const servedVersion = (url: string): Promise<string | null> =>
  versionOf(url, true).then(
    ({ version }) => version,
    () => null,
  );

export interface ServedFile {
  url: string;
  src: string;
  cors: boolean;
  version?: string;
  close: () => void;
  freshness: Promise<Freshness>;
}

const unsentHeaders = (url: string, profile: Profile) =>
  Object.keys(fileHeaders(url, profile)).filter((name) => !(name === AUTHORIZATION && tokenOf(profile)));

const blobbed = async (url: string, fetched = url): Promise<ServedFile> => {
  const src = await fetchObjectUrl(fetched);
  return { url, src, cors: false, close: () => revoke(src), freshness: SAME };
};

const inApp = async (url: string, target: string, headers: Record<string, string>, freshness: Promise<Freshness>): Promise<ServedFile> => {
  const id = crypto.randomUUID();
  const src = await invoke<string>("media_open", { id, url: target, headers });
  return { url, src, cors: true, close: () => void invoke("media_close", { id }).catch(() => undefined), freshness };
};

export const fetchWebFile = async (url: string, headers: Record<string, string>): Promise<Blob> => {
  const served = await inApp(url, url, headers, SAME);
  try {
    const response = await fetch(served.src);
    if (!response.ok) throw new Error(String(response.status));
    return await response.blob();
  } finally {
    served.close();
  }
};

const serveRemote = async (url: string): Promise<ServedFile> => {
  const relay = backend.active;
  const web = WEB_ADDRESS.test(url);
  if (web && isTauri) return inApp(url, url, {}, SAME);
  if (!web || !(await serverSettings.settledCapabilitiesFor(relay))?.remoteFiles) return { url, src: url, cors: false, close: () => undefined, freshness: SAME };
  const relayed = withQuery(`${baseUrlOf(relay)}/remote-file`, "url", url);
  if (unsentHeaders(relayed, relay).length) return blobbed(url, relayed);
  return { url, src: withToken(relayed, relay), cors: true, close: () => undefined, freshness: SAME };
};

export const serveFile = async (url: string, fresh = true): Promise<ServedFile> => {
  const profile = backend.profileOf(url);
  if (!servedBy(url, profile)) return serveRemote(url);
  if (!isTauri && unsentHeaders(url, profile).length) return blobbed(url);
  const { version, freshness } = await versionOf(url, fresh);
  const target = versioned(url, version);
  if (!isTauri) return { url, src: withToken(target, profile), cors: true, version, close: () => undefined, freshness };
  return { ...(await inApp(url, target, fileHeaders(url, profile), freshness)), version };
};

const serveRecalled = (url: string, _options: SourceOptions, fresh: boolean) => serveFile(url, fresh);

export const drawableUrl = (url: string) => (servedBy(url, backend.profileOf(url)) ? drawableImage(url) : url);

const mayBeJxl = (url: string) => {
  const path = servedPath(url);
  return needsUnpacking(path) || (servedFile(url) && isUnsure(path));
};

const isPdf = (url: string) => previewKindOf(servedPath(url)) === "pdf";

const unpacked = async (served: ServedFile): Promise<Blob | null> => {
  const file = await (await fetch(served.src)).arrayBuffer();
  return isJxl(new Uint8Array(file).subarray(0, JXL_HEAD_BYTES)) ? unpackJxl(file) : null;
};

const pictureOf = (served: ServedFile): Promise<Blob | null> | null => {
  if (isPdf(served.url)) return firstPage(served.src, renditionOf(served.url));
  return mayBeJxl(served.url) ? unpacked(served) : null;
};

const serveDrawable = async (url: string, _options: SourceOptions, fresh: boolean): Promise<ServedFile> => {
  const served = { ...(await serveFile(isPdf(url) ? fileOf(url) : drawableUrl(url), fresh)), url };
  try {
    const picture = await pictureOf(served);
    if (!picture) return served;
    const src = URL.createObjectURL(picture);
    return {
      ...served,
      src,
      close: () => {
        revoke(src);
        served.close();
      },
    };
  } catch (error) {
    served.close();
    throw error;
  }
};

const freshnessOf = (served: ServedFile) => served.freshness;

const settled = async () => undefined;

const closeServed = (served: ServedFile) => served.close();

const frameSources = new WeakMap<HTMLIFrameElement, string>();

const framedSources = () => [...document.querySelectorAll("iframe")].flatMap((frame) => frameSources.get(frame) ?? []);

/** Navigates the frame without adding an entry to the window's history. */
export const showInFrame = async (frame: HTMLIFrameElement, src: string) => {
  frameSources.set(frame, src);
  if (isTauri) await invoke("pages_framed", { sources: [...new Set([src, ...framedSources()])] });
  if (frameSources.get(frame) !== src) return;
  if (frame.hasAttribute("src")) frame.contentWindow?.location.replace(src);
  else frame.src = src;
};

export const reloadFrame = (frame: HTMLIFrameElement) => {
  const src = frameSources.get(frame);
  if (src) void showInFrame(frame, src);
};

const loaded = (node: HTMLImageElement) =>
  new Promise<void>((done, fail) => {
    const settled = new AbortController();
    const finish = (ok: boolean) => {
      settled.abort();
      if (ok) done();
      else fail(new Error(IMAGE_FAILED));
    };
    node.addEventListener("load", () => finish(true), { signal: settled.signal });
    node.addEventListener("error", () => finish(false), { signal: settled.signal });
  });

export const sourceAction = <O extends SourceOptions, T>(
  options: O,
  acquire: (url: string, options: O, fresh: boolean) => Promise<T>,
  place: (value: T) => Promise<void> | void,
  discard: (value: T) => void,
  prepare?: (value: T) => Promise<void>,
  freshness?: (value: T) => Promise<Freshness>,
) => {
  let held: T | null = null;
  let token = 0;
  let waiting: (() => void) | null = null;
  let following: (() => void) | null = null;

  const release = () => {
    if (held !== null) discard(held);
    held = null;
    waiting?.();
    waiting = null;
    following?.();
    following = null;
  };

  const refresh = async (source: string, ready: (value: T) => Promise<void>) => {
    const attempt = ++token;
    let value: T;
    try {
      value = await acquire(source, options, true);
    } catch {
      return;
    }
    try {
      await ready(value);
    } catch {
      discard(value);
      return;
    }
    if (attempt !== token) {
      discard(value);
      return;
    }
    const previous = held;
    held = value;
    await Promise.resolve(place(value)).catch(() => undefined);
    if (previous !== null) discard(previous);
  };

  const follow = (source: string) => {
    if (prepare) following = followSharedFile(source, () => void refresh(source, prepare));
  };

  const apply = async () => {
    const attempt = ++token;
    release();
    const sources = [options.url, options.fallback].filter(Boolean) as string[];
    let later = false;
    for (const source of sources) {
      try {
        const value = await acquire(source, options, false);
        if (attempt !== token) {
          discard(value);
          return;
        }
        held = value;
        await place(value);
        if (attempt !== token) return;
        options.onload?.();
        follow(source);
        void freshness?.(value).then((state) => {
          if (attempt !== token || state === "same") return;
          if (state === "gone") void apply();
          else void refresh(source, prepare ?? settled);
        });
        return;
      } catch (error) {
        if (attempt !== token) return;
        if (held !== null) discard(held);
        held = null;
        later ||= arrivesLater(error);
        continue;
      }
    }
    if (attempt !== token) return;
    options.onerror?.("damaged");
    if (later) waiting = awaitSharedFile(options.url, () => void apply());
  };

  void apply();

  return {
    update(next: O) {
      const moved = next.url !== options.url || next.fallback !== options.fallback;
      options = next;
      if (moved) void apply();
    },
    destroy() {
      token++;
      release();
    },
  };
};

const holdPlaced = (options: SourceOptions, place: (served: ServedFile) => void) =>
  sourceAction(options, serveRecalled, place, closeServed, undefined, freshnessOf);

export const holdMedia = (node: HTMLMediaElement, options: SourceOptions) => {
  let version: string | null = null;
  const source = holdPlaced(options, (served) => {
    version = served.version ?? null;
    node.crossOrigin = served.cors ? "anonymous" : null;
    node.src = served.src;
  });
  return { ...source, version: () => version };
};

const holdServed = (node: HTMLMediaElement | HTMLIFrameElement, options: SourceOptions) =>
  node instanceof HTMLIFrameElement ? holdPlaced(options, (served) => showInFrame(node, served.src)) : holdMedia(node, options);

export const servedSrc = (options: () => SourceOptions) => fromAction(holdServed, options);

const decoded = (served: ServedFile) => {
  const next = new Image();
  next.src = served.src;
  return next.decode();
};

interface Shown {
  url: string;
  src: string;
  width: number;
  height: number;
}

const shownImages = new Map<string, Map<HTMLImageElement, Shown>>();

const show = (node: HTMLImageElement, served: ServedFile) => {
  const file = fileOf(served.url);
  const holders = shownImages.get(file) ?? new Map<HTMLImageElement, Shown>();
  holders.set(node, { url: served.url, src: served.src, width: node.naturalWidth, height: node.naturalHeight });
  shownImages.set(file, holders);
};

const hide = (node: HTMLImageElement, src?: string) => {
  for (const [file, holders] of shownImages) {
    if (src !== undefined && holders.get(node)?.src !== src) continue;
    holders.delete(node);
    if (!holders.size) shownImages.delete(file);
  }
};

const paintedFor = (url: string, borrow: boolean): Shown | null => {
  const wanted = renditionIn(url);
  for (const shown of shownImages.get(fileOf(url))?.values() ?? []) {
    const whole = !reducedIn(renditionIn(shown.url), shown.width, shown.height);
    const same = whole && fitsIn(wanted, shown.width, shown.height);
    if (same || (borrow && (whole || coversIn(wanted, shown.width, shown.height)))) return shown;
  }
  return null;
};

const paintedLargest = (url: string): Shown | null =>
  [...(shownImages.get(fileOf(url))?.values() ?? [])].sort((one, other) => other.width - one.width)[0] ?? null;

export const holdImage = (node: HTMLImageElement, options: SourceOptions) => {
  const reuse = (requested: SourceOptions): SourceOptions => {
    const shown = paintedFor(requested.url, requested.borrow === true);
    const painted = shown ?? paintedLargest(requested.url);
    if (!painted) return requested;
    node.src = painted.src;
    if (node.complete && node.naturalWidth) requested.onload?.();
    else if (!shown) node.removeAttribute("src");
    return shown ? { ...requested, url: shown.url, fallback: null } : requested;
  };
  let requested = options;
  let effective = reuse(options);
  let placing: ServedFile | null = null;
  const action = sourceAction(
    effective,
    serveDrawable,
    async (served) => {
      placing = served;
      if (node.naturalWidth) await decoded(served);
      if (placing !== served) return;
      const done = loaded(node);
      node.src = served.src;
      await done;
      show(node, served);
    },
    (served) => {
      hide(node, served.src);
      closeServed(served);
    },
    decoded,
    freshnessOf,
  );
  return {
    update(next: SourceOptions) {
      const moved = next.url !== requested.url || next.fallback !== requested.fallback;
      requested = next;
      effective = moved ? reuse(next) : { ...next, url: effective.url, fallback: effective.fallback };
      action.update(effective);
    },
    destroy() {
      hide(node);
      action.destroy();
    },
  };
};

export const imageSrc = (options: () => SourceOptions) => fromAction(holdImage, options);
