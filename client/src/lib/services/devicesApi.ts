import {
  toCopySize,
  toDeviceFailure,
  toEmulatorArchive,
  toEmulatorCatalog,
  toDevicesState,
  toPairingOffer,
  type CopySize,
  type DeviceFailure,
  type DevicesState,
  type EmulatorArchive,
  type EmulatorCatalog,
  type PairingOffer,
} from "$lib/data/deviceModels";
import { judgeKey } from "$lib/data/keyGate.svelte";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { withQuery } from "$lib/data/url";
import { lockedProjectOf, type Profile } from "./backend.svelte";
import { createHttp, outcomeOf, type HttpResult, type Outcome } from "./http";
import type { TerminalInfo } from "./terminalApi";

type Wire = Record<string, unknown>;

export interface PackageSource {
  project: string | null;
  path: string;
}

export type DeviceOutcome<T> = Outcome<T, DeviceFailure>;

export interface EmulatorRequest {
  image: string;
  profile: string;
  name: string;
  accept: string[];
  archive: PackageSource | null;
}

const outcome = <T>(result: HttpResult<Wire>, parse: (data: Wire) => T): DeviceOutcome<T> =>
  outcomeOf(result, parse, toDeviceFailure);

const segment = (id: string) => encodeURIComponent(id);

const pathOf = (data: Wire) => (typeof data.path === "string" ? data.path : "");

export const createDevicesApi = (profile: () => Profile) => {
  const keyed = (key: string) => createHttp(profile, () => securityKeys.headers(key));
  const device = (serial: string) => `/devices/${segment(serial)}`;
  const saved = (id: string) => `/devices/saved/${segment(id)}`;
  const emulator = (name: string) => `/devices/emulators/${segment(name)}`;
  const changed = async (key: string, method: string, path: string, body?: unknown): Promise<DeviceOutcome<DevicesState>> =>
    outcome(await keyed(key).call<Wire>(method, path, undefined, body ?? {}), toDevicesState);

  return {
    async state(key: string): Promise<DeviceOutcome<DevicesState>> {
      const target = profile();
      const result = await keyed(key).call<Wire>("GET", "/devices");
      judgeKey(target, key, result);
      return outcome(result, toDevicesState);
    },

    installTools: (key: string) => changed(key, "POST", "/devices/tools/install"),

    async startPairing(key: string): Promise<DeviceOutcome<PairingOffer>> {
      return outcome(await keyed(key).call<Wire>("POST", "/devices/pairing", undefined, {}), toPairingOffer);
    },

    stopPairing: (key: string) => keyed(key).delete("/devices/pairing"),

    pair: (address: string, code: string, key: string) => changed(key, "POST", "/devices/pair", { address, code }),

    connect: (address: string, key: string) => changed(key, "POST", "/devices/connect", { address }),

    disconnect: (serial: string, key: string) => changed(key, "POST", `${device(serial)}/disconnect`),

    share: (serial: string, shared: boolean, key: string) => changed(key, "POST", `${device(serial)}/share`, { shared }),

    prepare: (serial: string, key: string) => changed(key, "POST", `${device(serial)}/prepare`),

    setSigning: (keyId: string, issuerId: string, privateKey: string, key: string) =>
      changed(key, "PUT", "/devices/signing", { key_id: keyId, issuer_id: issuerId, private_key: privateKey }),

    forgetSigning: (key: string) => changed(key, "DELETE", "/devices/signing"),

    rename: (id: string, name: string, key: string) => changed(key, "PATCH", saved(id), { name }),

    forget: (id: string, key: string) => changed(key, "DELETE", saved(id)),

    connectSaved: (id: string, address: string | null, key: string) => changed(key, "POST", `${saved(id)}/connect`, { address }),

    startEmulator: (name: string, key: string) => changed(key, "POST", `${emulator(name)}/start`),

    async copySize(name: string, key: string): Promise<DeviceOutcome<CopySize>> {
      return outcome(await keyed(key).call<Wire>("GET", `${emulator(name)}/copy`), toCopySize);
    },

    copyEmulator: (name: string, temporary: boolean, key: string) => changed(key, "POST", `${emulator(name)}/copy`, { temporary }),

    deleteEmulator: (name: string, key: string) => changed(key, "DELETE", emulator(name)),

    async catalog(key: string, local = false): Promise<DeviceOutcome<EmulatorCatalog>> {
      const path = local ? withQuery("/devices/emulators/catalog", "local", 1) : "/devices/emulators/catalog";
      return outcome(await keyed(key).call<Wire>("GET", path), toEmulatorCatalog);
    },

    async describeArchive(source: PackageSource, key: string): Promise<DeviceOutcome<EmulatorArchive>> {
      return outcome(await keyed(key).call<Wire>("POST", "/devices/emulators/archive", undefined, source), toEmulatorArchive);
    },

    createEmulator: (request: EmulatorRequest, key: string) => changed(key, "POST", "/devices/emulators", request),

    cancelCreation: (key: string) => changed(key, "DELETE", "/devices/creation"),

    async screenshot(serial: string, key: string): Promise<DeviceOutcome<string>> {
      const body = { project: lockedProjectOf(profile()) };
      return outcome(await keyed(key).call<Wire>("POST", `${device(serial)}/screenshot`, undefined, body), pathOf);
    },

    async install(serial: string, source: PackageSource, key: string): Promise<DeviceOutcome<string>> {
      return outcome(await keyed(key).call<Wire>("POST", `${device(serial)}/install`, undefined, source), (data) =>
        typeof data.output === "string" ? data.output : "",
      );
    },

    async logcat(serial: string, key: string): Promise<DeviceOutcome<TerminalInfo>> {
      return outcome(await keyed(key).call<Wire>("POST", `${device(serial)}/logcat`, undefined, {}), (data) => data as unknown as TerminalInfo);
    },
  };
};

export type DevicesApi = ReturnType<typeof createDevicesApi>;
