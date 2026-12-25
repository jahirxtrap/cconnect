import { t } from "$lib/i18n/index.svelte";
import { flag, list, number, record, strings, text, type Wire } from "./wire";

export type DeviceKind = "usb" | "wifi" | "emulator" | "network";

export type DevicePlatform = "android" | "ios";

export const DEVICE_READY = "device";
export const DEVICE_UNAUTHORIZED = "unauthorized";
export const DEVICE_OFFLINE = "offline";
export const DEVICE_UNTRUSTED = "untrusted";
export const DEVICE_DEVELOPER = "developer";
export const DEVICE_CONTROL = "control";
export const DEVICE_TOOLS = "tools";
export const DEVICE_INSTALLING = "installing";

export interface DeviceSigning {
  keyId: string;
  issuerId: string;
}

export interface DeviceTools {
  adb: boolean;
  scrcpy: boolean;
  goIos: boolean;
  emulator: boolean;
  missing: string[];
  download: number;
  installing: boolean;
}

export interface DeviceInfo {
  serial: string;
  platform: DevicePlatform;
  state: string;
  kind: DeviceKind;
  name: string;
  model: string;
  version: string;
  sdk: number | null;
  saved: string | null;
  avd: string | null;
  address: string | null;
  shared: boolean;
  shareAddress: string | null;
  shareCode: string | null;
  detail: string;
  workingChats: string[];
}

export interface SavedDevice {
  id: string;
  serial: string;
  name: string;
  model: string;
  address: string | null;
  platform: DevicePlatform;
  seenAt: number | null;
  found: boolean;
  connected: boolean;
}

export interface EmulatorInfo {
  name: string;
  label: string;
  device: string;
  api: number | null;
  serial: string | null;
  copyOf: string | null;
  temporary: boolean;
  size: number | null;
}

export type CreationStage = "emulator" | "image" | "unpack" | "create";

export interface EmulatorCreation {
  name: string;
  stage: CreationStage | null;
  progress: number;
  failure: string | null;
}

export interface EmulatorImage {
  id: string;
  api: string;
  play: boolean;
  label: string;
  installed: boolean;
  size: number | null;
  download: number;
  space: number;
  licenses: string[];
}

export interface DeviceProfile {
  id: string;
  name: string;
}

export interface EmulatorArchive {
  image: EmulatorImage;
  licenses: Record<string, string>;
}

export interface EmulatorCatalog {
  images: EmulatorImage[];
  profiles: DeviceProfile[];
  licenses: Record<string, string>;
  acceleration: { ok: boolean; detail: string } | null;
  free: number;
  failure: string | null;
}

export interface CopySize {
  size: number;
  limit: number | null;
  running: boolean;
}

export type PairingStatus = "waiting" | "pairing" | "paired" | "failed";

export interface PairingState {
  name: string;
  status: PairingStatus;
  detail: string;
  address: string;
}

export interface DevicesState {
  tools: DeviceTools;
  failure: string | null;
  iosFailure: string | null;
  iosSigning: DeviceSigning | null;
  scanning: boolean;
  devices: DeviceInfo[];
  saved: SavedDevice[];
  emulators: EmulatorInfo[];
  creating: EmulatorCreation | null;
  pairing: PairingState | null;
}

export interface PairingOffer {
  name: string;
  text: string;
}

export interface DeviceFailure {
  reason: string;
  detail: string;
}

export interface DeviceScreenState {
  running: boolean;
  name: string;
  width: number;
  height: number;
  codec: string;
  failure: string | null;
}

const KINDS: DeviceKind[] = ["usb", "wifi", "emulator", "network"];

const PLATFORMS: DevicePlatform[] = ["android", "ios"];

const PAIRING_STATUSES: PairingStatus[] = ["waiting", "pairing", "paired", "failed"];

const toPlatform = (raw: Wire): DevicePlatform => PLATFORMS.find((platform) => platform === raw.platform) ?? "android";

const toDevice = (raw: Wire): DeviceInfo => ({
  serial: text(raw, "serial") ?? "",
  platform: toPlatform(raw),
  state: text(raw, "state") ?? "",
  kind: KINDS.find((kind) => kind === raw.kind) ?? "usb",
  name: text(raw, "name") ?? "",
  model: text(raw, "model") ?? "",
  version: text(raw, "version") ?? "",
  sdk: number(raw, "sdk"),
  saved: text(raw, "saved"),
  avd: text(raw, "avd"),
  address: text(raw, "address"),
  shared: flag(raw, "shared"),
  shareAddress: text(raw, "share_address"),
  shareCode: text(raw, "share_code"),
  detail: text(raw, "detail") ?? "",
  workingChats: strings(raw, "working_chats"),
});

const toSaved = (raw: Wire): SavedDevice => ({
  id: text(raw, "id") ?? "",
  serial: text(raw, "serial") ?? "",
  name: text(raw, "name") ?? "",
  model: text(raw, "model") ?? "",
  address: text(raw, "address"),
  platform: toPlatform(raw),
  seenAt: number(raw, "seen_at"),
  found: flag(raw, "found"),
  connected: flag(raw, "connected"),
});

const toEmulator = (raw: Wire): EmulatorInfo => ({
  name: text(raw, "name") ?? "",
  label: text(raw, "label") ?? "",
  device: text(raw, "device") ?? "",
  api: number(raw, "api"),
  serial: text(raw, "serial"),
  copyOf: text(raw, "copy_of"),
  temporary: flag(raw, "temporary"),
  size: number(raw, "size"),
});

const CREATION_STAGES: CreationStage[] = ["emulator", "image", "unpack", "create"];

const toCreation = (raw: Wire): EmulatorCreation | null => {
  const name = text(raw, "name");
  if (!name) return null;
  return {
    name,
    stage: CREATION_STAGES.find((stage) => stage === raw.stage) ?? null,
    progress: number(raw, "progress") ?? 0,
    failure: text(raw, "failure"),
  };
};

const toImage = (raw: Wire): EmulatorImage => ({
  id: text(raw, "id") ?? "",
  api: text(raw, "api") ?? "",
  play: flag(raw, "play"),
  label: text(raw, "label") ?? "",
  installed: flag(raw, "installed"),
  size: number(raw, "size"),
  download: number(raw, "download") ?? 0,
  space: number(raw, "space") ?? 0,
  licenses: strings(raw, "licenses"),
});

const licenseTexts = (raw: Wire): Record<string, string> => {
  const licenses = record(raw, "licenses");
  return Object.fromEntries(Object.keys(licenses).map((id) => [id, text(licenses, id) ?? ""]));
};

export const toEmulatorArchive = (raw: Wire): EmulatorArchive => ({
  image: toImage(record(raw, "image")),
  licenses: licenseTexts(raw),
});

export const toEmulatorCatalog = (raw: Wire): EmulatorCatalog => {
  const acceleration = record(raw, "acceleration");
  return {
    images: list(raw, "images").map(toImage),
    profiles: list(raw, "profiles").map((item) => ({ id: text(item, "id") ?? "", name: text(item, "name") ?? "" })),
    licenses: licenseTexts(raw),
    acceleration: "ok" in acceleration ? { ok: flag(acceleration, "ok"), detail: text(acceleration, "detail") ?? "" } : null,
    free: number(raw, "free") ?? 0,
    failure: text(raw, "failure"),
  };
};

export const toCopySize = (raw: Wire): CopySize => ({
  size: number(raw, "size") ?? 0,
  limit: number(raw, "limit"),
  running: flag(raw, "running"),
});

export const emulatorCopyText = (emulator: EmulatorInfo | undefined): string | false =>
  !!emulator?.copyOf && t(emulator.temporary ? "EMULATOR_TEMPORARY_COPY_OF" : "EMULATOR_COPY_OF", emulator.copyOf);

const toSigning = (raw: Wire): DeviceSigning | null => {
  const keyId = text(raw, "key_id");
  return keyId ? { keyId, issuerId: text(raw, "issuer_id") ?? "" } : null;
};

const toPairing = (raw: Wire): PairingState | null => {
  const name = text(raw, "name");
  if (!name) return null;
  return {
    name,
    status: PAIRING_STATUSES.find((status) => status === raw.status) ?? "waiting",
    detail: text(raw, "detail") ?? "",
    address: text(raw, "address") ?? "",
  };
};

export const toDevicesState = (raw: Wire): DevicesState => {
  const tools = record(raw, "tools");
  return {
    tools: {
      adb: flag(tools, "adb"),
      scrcpy: flag(tools, "scrcpy"),
      goIos: flag(tools, "go_ios"),
      emulator: flag(tools, "emulator"),
      missing: strings(tools, "missing"),
      download: number(tools, "download") ?? 0,
      installing: flag(tools, "installing"),
    },
    failure: text(raw, "failure"),
    iosFailure: text(raw, "ios_failure"),
    iosSigning: toSigning(record(raw, "ios_signing")),
    scanning: flag(raw, "scanning"),
    devices: list(raw, "devices").map(toDevice),
    saved: list(raw, "saved").map(toSaved),
    emulators: list(raw, "emulators").map(toEmulator),
    creating: toCreation(record(raw, "creating")),
    pairing: toPairing(record(raw, "pairing")),
  };
};

export const toPairingOffer = (raw: Wire): PairingOffer => ({ name: text(raw, "name") ?? "", text: text(raw, "text") ?? "" });

export const toDeviceScreenState = (raw: Wire): DeviceScreenState => ({
  running: flag(raw, "running"),
  name: text(raw, "name") ?? "",
  width: number(raw, "width") ?? 0,
  height: number(raw, "height") ?? 0,
  codec: text(raw, "codec") ?? "",
  failure: text(raw, "failure"),
});

export const toDeviceFailure = (raw: unknown): DeviceFailure | null => {
  if (!raw || typeof raw !== "object") return null;
  const reason = text(raw as Wire, "reason");
  return reason ? { reason, detail: text(raw as Wire, "detail") ?? "" } : null;
};

const WITHOUT_DETAIL = new Set(["missing", "unauthorized", "offline", "booting", "tools", "untrusted", "developer", "control", "unpaired"]);

const REASON_KEYS: Record<string, string> = {
  missing: "DEVICE_REASON_MISSING",
  invalid: "DEVICE_REASON_INVALID",
  pair: "DEVICE_REASON_PAIR",
  connect: "DEVICE_REASON_CONNECT",
  emulator: "DEVICE_REASON_EMULATOR",
  screenshot: "DEVICE_REASON_SCREENSHOT",
  screen: "DEVICE_REASON_SCREEN",
  tools: "DEVICE_REASON_TOOLS",
  install: "DEVICE_REASON_INSTALL",
  adb: "DEVICE_REASON_ADB",
  "go-ios": "DEVICE_REASON_GO_IOS",
  wda: "DEVICE_REASON_WDA",
  blocked: "STORAGE_USB_REFUSED",
  storage: "FILES_REASON_FAILED",
  unpaired: "DEVICE_REASON_UNPAIRED",
  signing: "DEVICE_REASON_SIGNING",
  catalog: "DEVICE_REASON_CATALOG",
  create: "DEVICE_REASON_CREATE",
  unauthorized: "DEVICE_UNAUTHORIZED",
  offline: "DEVICE_OFFLINE",
  booting: "DEVICE_BOOTING",
  untrusted: "DEVICE_UNTRUSTED",
  developer: "DEVICE_DEVELOPER",
  control: "DEVICE_CONTROL",
};

export const failureDetail = (detail: string): string => detail.trim().split("\n").at(-1)?.trim() ?? "";

export const deviceFailureParts = (failure: DeviceFailure | null): { text: string; detail: string } => {
  if (!failure) return { text: t("CONNECTION_ERROR"), detail: "" };
  const key = REASON_KEYS[failure.reason];
  const detail = WITHOUT_DETAIL.has(failure.reason) ? "" : failureDetail(failure.detail);
  return key ? { text: t(key), detail } : { text: detail, detail: "" };
};

export const deviceFailureText = (failure: DeviceFailure | null): string => {
  const { text, detail } = deviceFailureParts(failure);
  return [text, detail].filter(Boolean).join("\n");
};

/** Why a connected device refused something on its files, where what is missing is the file. */
export const deviceFilesFailureText = (failure: DeviceFailure | null): string =>
  failure?.reason === "missing" ? t("DATABASE_REASON_MISSING") : deviceFailureText(failure);

const KIND_KEYS: Record<DeviceKind, string> = {
  usb: "DEVICE_USB",
  wifi: "DEVICE_WIFI",
  emulator: "DEVICE_EMULATOR",
  network: "DEVICE_NETWORK",
};

export const deviceKindText = (kind: DeviceKind): string => t(KIND_KEYS[kind]);

const LOG_KEYS: Record<DevicePlatform, string> = { android: "DEVICE_LOGCAT", ios: "DEVICE_SYSLOG" };

export const deviceLogText = (platform: DevicePlatform): string => t(LOG_KEYS[platform]);

const INSTALL_KEYS: Record<DevicePlatform, string> = { android: "DEVICE_INSTALL_APK", ios: "DEVICE_INSTALL_IPA" };

export const deviceInstallText = (platform: DevicePlatform): string => t(INSTALL_KEYS[platform]);

const VERSION_KEYS: Record<DevicePlatform, string> = { android: "DEVICE_ANDROID", ios: "DEVICE_IOS" };

export const deviceVersionText = (platform: DevicePlatform, version: string): string | null =>
  version ? t(VERSION_KEYS[platform], version) : null;

const STATE_KEYS: Record<string, string> = {
  [DEVICE_UNAUTHORIZED]: "DEVICE_UNAUTHORIZED",
  [DEVICE_OFFLINE]: "DEVICE_OFFLINE",
  booting: "DEVICE_BOOTING",
  [DEVICE_UNTRUSTED]: "DEVICE_UNTRUSTED",
  [DEVICE_DEVELOPER]: "DEVICE_DEVELOPER",
  [DEVICE_CONTROL]: "DEVICE_CONTROL",
  [DEVICE_TOOLS]: "DEVICE_TOOLS",
  [DEVICE_INSTALLING]: "DEVICE_INSTALLING",
};

export const deviceStateText = (device: DeviceInfo): string | null =>
  device.state === DEVICE_READY ? null : t(STATE_KEYS[device.state] ?? "CONNECTING");
