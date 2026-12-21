import { securityKeys } from "$lib/data/securityKeys.svelte";
import { authHeadersOf, baseUrlOf, lockedProjectOf, type Profile } from "./backend.svelte";
import { createHttp } from "./http";
import { encodePath, fileApiAt, parseEntry, type SharedEntry } from "./sharedApi";
import type { UploadTarget } from "./uploadApi";

type Wire = Record<string, unknown>;

const PERCENT = 100;

const storageOf = (serial: string) => `/devices/${encodeURIComponent(serial)}/storage`;

export const deviceFileUrl = (profile: Profile, serial: string, path: string) =>
  `${baseUrlOf(profile)}${storageOf(serial)}/${encodePath(path)}`;

export const deviceUploads = (profile: Profile, serial: string): UploadTarget => ({
  key: `device|${profile?.id ?? ""}|${serial}`,
  url: (path, policy) => `${deviceFileUrl(profile, serial, path)}?policy=${policy}`,
  headers: () => ({ ...authHeadersOf(profile), ...securityKeys.headersFor(profile) }),
});

export const createDeviceStorageApi = (profile: Profile, serial: string) => {
  const client = createHttp(() => profile, () => securityKeys.headersFor(profile));
  const root = storageOf(serial);
  return {
    ...fileApiAt(client, root),

    async list(path: string): Promise<SharedEntry[] | null> {
      const data = await client.get<Wire[]>(root, { path });
      return Array.isArray(data) ? data.map(parseEntry) : null;
    },

    async toShared(path: string, onProgress: (value: number) => void, signal: AbortSignal): Promise<string | null> {
      let saved: string | null = null;
      const told = (line: Wire) => {
        if (typeof line.percent === "number") onProgress(line.percent / PERCENT);
        if (typeof line.path === "string") saved = line.path;
      };
      return (await client.lines(`${root}/shared`, { path, project: lockedProjectOf(profile) }, told, signal)) ? saved : null;
    },
  };
};
