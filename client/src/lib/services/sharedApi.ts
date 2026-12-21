import { securityKeys } from "$lib/data/securityKeys.svelte";
import { serverSettings } from "$lib/data/serverSettings.svelte";
import { backend, baseUrlOf, type Profile } from "./backend.svelte";
import type { Capabilities } from "./capabilitiesApi";
import { createHttp, http, type HttpClient } from "./http";
import { fittedImage } from "./imageSize";
import { projectFileOf } from "./projectFilesApi";

export interface SharedEntry {
  name: string;
  file: string;
  isDir: boolean;
  size: number;
  modified: number;
  items: number;
  link: string;
  missing: boolean;
  role: string;
  expiresAt: number | null;
}

export interface TempHolder {
  path: string;
  expiresAt: number;
}

export const TEMP_ROLE = "temp";

export type ClashPolicy = "keep" | "replace" | "skip";

type Wire = Record<string, any>;

export const encodePath = (path: string) =>
  path
    .split("/")
    .filter(Boolean)
    .map((segment) => encodeURIComponent(segment))
    .join("/");

const decodeSegment = (segment: string) => {
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment;
  }
};

export const parseEntry = (raw: Wire): SharedEntry => ({
  name: raw.name ?? "",
  file: raw.file ?? raw.name ?? "",
  isDir: raw.is_dir === true,
  size: raw.size ?? 0,
  modified: raw.modified ?? 0,
  items: raw.items ?? 0,
  link: raw.link ?? "",
  missing: raw.missing === true,
  role: raw.role ?? "",
  expiresAt: typeof raw.expires_at === "number" ? raw.expires_at : null,
});

export const parseHolder = (raw: Wire | null | undefined): TempHolder | null =>
  typeof raw?.path === "string" && typeof raw.expires_at === "number" ? { path: raw.path, expiresAt: raw.expires_at } : null;

export const sharedPrefix = (profile: Profile = backend.active) => `${baseUrlOf(profile)}/shared/`;

export const downloadUrl = (path: string, profile: Profile = backend.active) =>
  `${sharedPrefix(profile)}${encodePath(path)}`;

export const relativeFromUrl = (url: string, profile: Profile = backend.sharedProfileOf(url)): string | null => {
  const prefix = sharedPrefix(profile);
  if (!url.startsWith(prefix)) return null;
  return url.slice(prefix.length).split("?")[0].split("/").map(decodeSegment).join("/");
};

export const servedProfileOf = (url: string): Profile => {
  const profile = backend.sharedProfileOf(url);
  if (relativeFromUrl(url, profile) !== null) return profile;
  return projectFileOf(url) ? backend.active : null;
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

export const sharedFolderUrl = (url: string, profile: Profile = backend.sharedProfileOf(url)): string | null => {
  const route = url.split("?")[0];
  return route.startsWith(sharedPrefix(profile)) ? route.slice(0, route.lastIndexOf("/") + 1) : null;
};

export const archiveFileUrl = (path: string, inner: string, profile: Profile = backend.active) =>
  `${baseUrlOf(profile)}/shared-archive-file?path=${encodeURIComponent(path)}&inner=${encodeURIComponent(inner)}`;

const machine = createHttp(
  () => backend.active,
  () => securityKeys.headersFor(backend.active),
);

export const fileApiAt = (client: HttpClient, root: string) => ({
  async remove(path: string): Promise<boolean> {
    return (await client.delete(`${root}/${encodePath(path)}`)) !== null;
  },

  async search(path: string, query: string): Promise<SharedEntry[] | null> {
    const data = await client.get<Wire[]>(`${root}-search`, { q: query, path });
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

export const createSharedApi = (client: HttpClient) => ({
  ...fileApiAt(client, "/shared"),

  async info(path: string): Promise<Wire | null> {
    return await client.get<Wire>("/shared-info", { path });
  },

  async archiveList(path: string, inner = ""): Promise<SharedEntry[] | null> {
    const data = await client.get<Wire[]>("/shared-archive", { path, inner });
    return Array.isArray(data) ? data.map(parseEntry) : null;
  },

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

  async compressFormats(): Promise<string[] | null> {
    const data = await client.get<Wire>("/shared-capabilities");
    return data?.compress_formats ?? null;
  },

  async compress(paths: string[], format = "zip", name: string | null = null): Promise<boolean> {
    return (
      (await client.post("/shared/compress", { paths, format, ...(name ? { name } : {}) })) !== null
    );
  },

  async extract(
    path: string,
    options: { dest?: string; intoFolder?: boolean; members?: string[] | null; base?: string } = {},
  ): Promise<boolean> {
    return (
      (await client.post("/shared/extract", {
        path,
        ...(options.dest === undefined ? {} : { dest: options.dest }),
        into_folder: options.intoFolder ?? true,
        ...(options.members ? { members: options.members } : {}),
        ...(options.base ? { base: options.base } : {}),
      })) !== null
    );
  },
});

export const sharedApi = createSharedApi(http);
