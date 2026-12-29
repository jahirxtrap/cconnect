import { decodePath, encodePath } from "$lib/data/paths";
import { toFileKind, type FileKind } from "$lib/data/previewKind";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { serverSettings } from "$lib/data/serverSettings.svelte";
import { backend, baseUrlOf, type Profile } from "./backend.svelte";
import type { Capabilities } from "./capabilitiesApi";
import { createHttp, http, type HttpClient, type HttpResult } from "./http";
import { fittedImage } from "./imageSize";
import { archiveKey, LEFT_LOCKED, onArchive, opensArchive, type ArchivePlace } from "./lockedArchives";
import { projectFileOf } from "./projectFilesApi";
import { remoteFileOf } from "./remoteFileUrl";

export interface SharedEntry {
  name: string;
  file: string;
  isDir: boolean;
  size: number;
  modified: number;
  items: number;
  link: string;
  missing: boolean;
  locked: boolean;
  hidden: boolean;
  role: string;
  expiresAt: number | null;
  kind: FileKind | null;
}

export interface TempHolder {
  path: string;
  expiresAt: number;
}

export const TEMP_ROLE = "temp";

const SHARED_ARCHIVE = "/shared-archive";

export type ClashPolicy = "keep" | "replace" | "skip";

type Wire = Record<string, any>;

export const parseEntry = (raw: Wire): SharedEntry => ({
  name: raw.name ?? "",
  file: raw.file ?? raw.name ?? "",
  isDir: raw.is_dir === true,
  size: raw.size ?? 0,
  modified: raw.modified ?? 0,
  items: raw.items ?? 0,
  link: raw.link ?? "",
  missing: raw.missing === true,
  locked: raw.locked === true,
  hidden: raw.hidden === true,
  role: raw.role ?? "",
  expiresAt: typeof raw.expires_at === "number" ? raw.expires_at : null,
  kind: toFileKind(raw.kind),
});

export const entryNamed = (entries: SharedEntry[], name: string): SharedEntry | null =>
  entries.find((entry) => entry.file === name) ?? entries.find((entry) => entry.name === name) ?? null;

export const parseHolder = (raw: Wire | null | undefined): TempHolder | null =>
  typeof raw?.path === "string" && typeof raw.expires_at === "number" ? { path: raw.path, expiresAt: raw.expires_at } : null;

const sharedPrefix = (profile: Profile = backend.active) => `${baseUrlOf(profile)}/shared/`;

export const downloadUrl = (path: string, profile: Profile = backend.active) =>
  `${sharedPrefix(profile)}${encodePath(path)}`;

export const relativeFromUrl = (url: string, profile: Profile = backend.profileOf(url)): string | null => {
  const prefix = sharedPrefix(profile);
  if (!url.startsWith(prefix)) return null;
  return decodePath(url.slice(prefix.length).split("?")[0]);
};

export const servedProfileOf = (url: string): Profile => {
  const profile = backend.profileOf(url);
  const served = relativeFromUrl(url, profile) !== null || projectFileOf(url, profile) || remoteFileOf(url, profile);
  return served ? profile : null;
};

const servedCapabilitiesOf = (url: string): Capabilities | null | undefined => {
  const profile = servedProfileOf(url);
  if (!profile) return null;
  const capabilities = serverSettings.capabilitiesFor(profile);
  if (capabilities === undefined) return profile.id === backend.active?.id ? undefined : null;
  return capabilities;
};

export const videoStillOf = (url: string): string | null | undefined => {
  const capabilities = servedCapabilitiesOf(url);
  if (capabilities === undefined) return undefined;
  return capabilities?.videoStills ? url : null;
};

/** Whether its server turns what no webview plays or draws into something it does, once known. */
export const mediaConverted = (url: string): boolean | undefined => {
  const profile = servedProfileOf(url);
  return profile ? serverSettings.capabilitiesFor(profile)?.mediaStreams : false;
};

export const audioCoverOf = (url: string): string | null | undefined => {
  const capabilities = servedCapabilitiesOf(url);
  if (capabilities === undefined) return undefined;
  return capabilities?.audioCovers ? url : null;
};

export const fileInfoServed = (url: string): boolean | undefined => {
  const capabilities = servedCapabilitiesOf(url);
  return capabilities === undefined ? undefined : capabilities?.fileInfo === true;
};

export const fittedImageOf = (url: string, pixels: number): string | undefined => {
  const capabilities = servedCapabilitiesOf(url);
  if (capabilities === undefined) return undefined;
  const limit = capabilities?.renditionLimit;
  return limit ? fittedImage(url, Math.min(pixels, limit)) : url;
};

export const sharedFolderUrl = (url: string, profile: Profile = backend.profileOf(url)): string | null => {
  const route = url.split("?")[0];
  return route.startsWith(sharedPrefix(profile)) ? route.slice(0, route.lastIndexOf("/") + 1) : null;
};

const sharedArchive = (path: string, profile: Profile): ArchivePlace => ({ profile, root: SHARED_ARCHIVE, path });

export const archiveFileUrl = (path: string, inner: string, profile: Profile = backend.active) => {
  const query = new URLSearchParams({ path, inner, key: archiveKey(sharedArchive(path, profile)) });
  return `${baseUrlOf(profile)}${SHARED_ARCHIVE}-file?${query}`;
};

const machine = createHttp(
  () => backend.active,
  () => securityKeys.headersFor(backend.active),
);

export const fileApiAt = (client: HttpClient, root: string) => ({
  info: (path: string) => client.get<Wire>(`${root}-info`, { path }),

  async remove(path: string): Promise<boolean> {
    return (await client.delete(`${root}/${encodePath(path)}`)) !== null;
  },

  async search(path: string, query: string, hidden: boolean): Promise<SharedEntry[] | null> {
    const data = await client.get<Wire[]>(`${root}-search`, { q: query, path, hidden: String(hidden) });
    return Array.isArray(data) ? data.map(parseEntry) : null;
  },

  async mkdir(path: string): Promise<boolean> {
    return (await client.post(`${root}/folder`, { path })) !== null;
  },

  async rename(path: string, name: string): Promise<boolean> {
    return (await client.post(`${root}/rename`, { path, name })) !== null;
  },

  async absolutePaths(paths: string[]): Promise<string[] | null> {
    const data = await client.post<string[]>(`${root}/paths`, { paths });
    return Array.isArray(data) ? data : null;
  },

  async clashes(paths: string[], dest: string): Promise<string[]> {
    const data = await client.post<Wire>(`${root}/clashes`, { paths, dest });
    return (data?.names as string[]) ?? [];
  },

  async move(paths: string[], dest: string, policy: ClashPolicy = "keep"): Promise<boolean> {
    return (await client.post(`${root}/move`, { paths, dest, policy })) !== null;
  },

  async copy(paths: string[], dest: string, policy: ClashPolicy = "keep"): Promise<boolean> {
    return (await client.post(`${root}/copy`, { paths, dest, policy })) !== null;
  },
});

export type FileApi = ReturnType<typeof fileApiAt>;

const UNLOCK_ROUTE = `${SHARED_ARCHIVE}-unlock`;

const openedArchive = <T>(client: HttpClient, path: string, run: (key: string) => Promise<HttpResult<T>>) =>
  onArchive(sharedArchive(path, backend.active), client, UNLOCK_ROUTE, run);

export const createSharedApi = (client: HttpClient) => ({
  ...fileApiAt(client, "/shared"),

  async archiveList(path: string, inner = ""): Promise<SharedEntry[] | null | typeof LEFT_LOCKED> {
    const data = await openedArchive(client, path, (key) => client.call<Wire[]>("GET", SHARED_ARCHIVE, { path, inner, key }));
    return Array.isArray(data) ? data.map(parseEntry) : data === LEFT_LOCKED ? data : null;
  },

  opensArchive: (path: string) => opensArchive(sharedArchive(path, backend.active), client, UNLOCK_ROUTE),

  async link(source: string, dest = ""): Promise<string | null> {
    const data = await machine.post<{ path?: string }>("/shared/link", { source, dest });
    return data?.path ?? null;
  },

  async materialize(path: string): Promise<string | null> {
    const data = await client.post<{ path?: string }>("/shared/materialize", { path });
    return data?.path ?? null;
  },

  async setExpiry(path: string, expiresAt: number): Promise<boolean> {
    return (await client.post("/shared/expiry", { path, expires_at: expiresAt })) !== null;
  },

  async compressFormats(): Promise<{ all: string[]; locked: string[] } | null> {
    const data = await client.get<Wire>("/shared-capabilities");
    return data ? { all: data.compress_formats ?? [], locked: data.password_formats ?? [] } : null;
  },

  async compress(paths: string[], format: string, name: string, password: string): Promise<boolean> {
    return (await client.post("/shared/compress", { paths, format, name, ...(password ? { password } : {}) })) !== null;
  },

  async extract(
    path: string,
    options: { dest?: string; intoFolder?: boolean; members?: string[] | null; base?: string } = {},
  ): Promise<boolean> {
    const done = await openedArchive(client, path, (key) =>
      client.call("POST", "/shared/extract", undefined, {
        path,
        key,
        ...(options.dest === undefined ? {} : { dest: options.dest }),
        into_folder: options.intoFolder ?? true,
        ...(options.members ? { members: options.members } : {}),
        ...(options.base ? { base: options.base } : {}),
      }),
    );
    return done !== null && done !== LEFT_LOCKED;
  },
});

export const sharedApi = createSharedApi(http);
