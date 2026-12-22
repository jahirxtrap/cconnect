import { toDeviceFailure, type DeviceFailure } from "$lib/data/deviceModels";
import { fileNameOf } from "$lib/data/paths";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { transfers, type TransferRun } from "$lib/data/transfers.svelte";
import { authHeadersOf, lockedProjectOf, type Profile } from "./backend.svelte";
import { deviceFileUrl, deviceStorageRoot } from "./deviceFileUrl";
import { createHttp, outcomeOf, type Outcome } from "./http";
import { downloadUrl, fileApiAt, parseEntry, type SharedEntry } from "./sharedApi";
import type { UploadTarget } from "./uploadApi";

type Wire = Record<string, unknown>;

export type StorageKind = "internal" | "card" | "usb";

export interface StorageUnit {
  id: string;
  kind: StorageKind;
  access: "open" | "granted" | "blocked";
  label: string;
  used: number;
  total: number;
}

const PERCENT = 100;

export const deviceUploads = (profile: Profile, serial: string): UploadTarget => ({
  key: `device|${profile?.id ?? ""}|${serial}`,
  url: (path, policy) => `${deviceFileUrl(profile, serial, path)}?policy=${policy}`,
  headers: () => ({ ...authHeadersOf(profile), ...securityKeys.headersFor(profile) }),
});

export const createDeviceStorageApi = (profile: Profile, serial: string) => {
  const client = createHttp(() => profile, () => securityKeys.headersFor(profile));
  const root = deviceStorageRoot(serial);
  return {
    ...fileApiAt(client, root),

    units: () => client.get<StorageUnit[]>(`${root}-units`),

    async allowUsb(allowed: boolean): Promise<Outcome<StorageUnit[], DeviceFailure>> {
      const result = await client.call<StorageUnit[]>("POST", `${root}-usb`, undefined, { allowed });
      return outcomeOf(result, (found) => found, toDeviceFailure);
    },

    async list(path: string): Promise<SharedEntry[] | null> {
      const data = await client.get<Wire[]>(root, { path });
      return Array.isArray(data) ? data.map(parseEntry) : null;
    },

    async toShared(path: string): Promise<string | null> {
      let saved = null as string | null;
      const run: TransferRun = async (onProgress, signal, _keep, land) => {
        const told = (line: Wire) => {
          if (typeof line.percent === "number") onProgress(line.percent / PERCENT);
          if (typeof line.path === "string") saved = line.path;
        };
        const done = await client.lines(`${root}/shared`, { path, project: lockedProjectOf(profile) }, told, signal);
        if (!done || saved === null) return false;
        land(downloadUrl(saved, profile));
        return true;
      };
      const url = deviceFileUrl(profile, serial, path);
      return (await transfers.task("upload", fileNameOf(path), run, url, "queue")) ? saved : null;
    },
  };
};
