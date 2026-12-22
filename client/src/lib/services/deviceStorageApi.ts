import { toDeviceFailure, type DeviceFailure } from "$lib/data/deviceModels";
import type { Profile } from "./backend.svelte";
import { outcomeOf, type Outcome } from "./http";
import { createRemoteFilesApi, remoteHttp } from "./remoteFilesApi";
import { remoteRoot, type RemotePlace } from "./remoteFileUrl";

export type StorageKind = "internal" | "card" | "usb";

export interface StorageUnit {
  id: string;
  kind: StorageKind;
  access: "open" | "granted" | "blocked";
  label: string;
  used: number;
  total: number;
}

export const deviceStorage = (serial: string): RemotePlace => ({ kind: "device", id: serial });

export const createDeviceStorageApi = (profile: Profile, serial: string, refused?: (raw: unknown) => void) => {
  const client = remoteHttp(profile);
  const root = remoteRoot(deviceStorage(serial));
  return {
    ...createRemoteFilesApi(profile, deviceStorage(serial), refused),

    units: () => client.get<StorageUnit[]>(`${root}-units`),

    async allowUsb(allowed: boolean): Promise<Outcome<StorageUnit[], DeviceFailure>> {
      const result = await client.call<StorageUnit[]>("POST", `${root}-usb`, undefined, { allowed });
      return outcomeOf(result, (found) => found, toDeviceFailure);
    },
  };
};
