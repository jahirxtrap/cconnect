import { t } from "$lib/i18n/index.svelte";
import { failureDetail } from "./deviceModels";
import { DEFAULT_SSH_PORT } from "./sshStore.svelte";
import { flag, list, number, record, strings, text, type Wire } from "./wire";

export type SshAuth = "password" | "key";

export interface TailnetMachine {
  name: string;
  dns: string;
  address: string;
  os: string | null;
  online: boolean;
  own: boolean;
  cconnect: { url: string; version: string } | null;
}

export interface ServerVpn {
  id: string;
  name: string;
  address: string | null;
  claude: boolean;
  connected: boolean;
}

export interface SystemVpn {
  name: string;
  kind: string;
  connected: boolean;
}

export interface ServerTool {
  name: string;
  supported: boolean;
  installed: boolean;
  download: number;
  installing: boolean;
}

export interface ServerSshHost {
  id: string;
  name: string;
  host: string;
  port: number;
  user: string;
  auth: SshAuth;
  keyId: string | null;
  vpnId: string | null;
  claude: boolean;
  os: string | null;
}

export interface HostKeyQuestion {
  host: ServerSshHost;
  fingerprint: string;
  answer: (trusted: boolean) => void;
}

export interface ServerSshKey {
  id: string;
  name: string;
  algorithm: string;
  publicKey: string;
  hosts: string[];
}

export type TunnelKind = "public" | "ssh" | "database";

export interface Tunnel {
  kind: TunnelKind;
  id: string;
  host: string;
  port: number;
  local: number;
  hostId: string | null;
  openedBy: string | null;
  name: string | null;
  via: string | null;
  url: string | null;
  detail: string;
}

export interface ListeningPort {
  port: number;
  name: string;
  network: boolean;
  chat: string | null;
}

export interface ConnectionsState {
  scanned: boolean;
  tailnet: TailnetMachine[] | null;
  vpns: ServerVpn[];
  systemVpns: SystemVpn[];
  tools: ServerTool;
  tunnelTools: ServerTool;
  hosts: ServerSshHost[];
  keys: ServerSshKey[];
  tunnels: Tunnel[];
  ports: ListeningPort[];
}

export interface ConnectionFailure {
  reason: string;
  detail: string;
}

export const TUNNEL_BY_CLAUDE = "claude";

const MAX_PORT = 65535;

export const portOf = (value: string): number | null => {
  const port = Number.parseInt(value, 10);
  return port > 0 && port <= MAX_PORT ? port : null;
};

export const toolMissing = (tool: ServerTool | undefined): boolean => !!tool && tool.supported && !tool.installed;

const toMachine = (raw: Wire): TailnetMachine => {
  const served = record(raw, "cconnect");
  return {
    name: text(raw, "name") ?? "",
    dns: text(raw, "dns") ?? "",
    address: text(raw, "address") ?? "",
    os: text(raw, "os"),
    online: flag(raw, "online"),
    own: flag(raw, "own"),
    cconnect: text(served, "url") ? { url: text(served, "url") ?? "", version: text(served, "version") ?? "" } : null,
  };
};

const toVpn = (raw: Wire): ServerVpn => ({
  id: text(raw, "id") ?? "",
  name: text(raw, "name") ?? "",
  address: text(raw, "address"),
  claude: flag(raw, "claude"),
  connected: flag(raw, "connected"),
});

const toHost = (raw: Wire): ServerSshHost => ({
  id: text(raw, "id") ?? "",
  name: text(raw, "name") ?? "",
  host: text(raw, "host") ?? "",
  port: number(raw, "port") ?? DEFAULT_SSH_PORT,
  user: text(raw, "user") ?? "",
  auth: text(raw, "auth") === "key" ? "key" : "password",
  keyId: text(raw, "key_id"),
  vpnId: text(raw, "vpn_id"),
  claude: flag(raw, "claude"),
  os: text(raw, "os"),
});

const toKey = (raw: Wire): ServerSshKey => ({
  id: text(raw, "id") ?? "",
  name: text(raw, "name") ?? "",
  algorithm: text(raw, "algorithm") ?? "",
  publicKey: text(raw, "public_key") ?? "",
  hosts: strings(raw, "hosts"),
});

const toTool = (raw: Wire): ServerTool => ({
  name: text(raw, "name") ?? "",
  supported: flag(raw, "supported"),
  installed: flag(raw, "installed"),
  download: number(raw, "download") ?? 0,
  installing: flag(raw, "installing"),
});

const toTunnel = (raw: Wire): Tunnel => ({
  kind: (text(raw, "kind") ?? "ssh") as TunnelKind,
  id: text(raw, "id") ?? "",
  host: text(raw, "host") ?? "",
  port: number(raw, "port") ?? 0,
  local: number(raw, "local") ?? 0,
  hostId: text(raw, "host_id"),
  openedBy: text(raw, "opened_by"),
  name: text(raw, "name"),
  via: text(raw, "via"),
  url: text(raw, "url"),
  detail: text(raw, "detail") ?? "",
});

const toPort = (raw: Wire): ListeningPort => ({
  port: number(raw, "port") ?? 0,
  name: text(raw, "name") ?? "",
  network: flag(raw, "network"),
  chat: text(raw, "chat"),
});

export const toConnectionsState = (raw: Wire): ConnectionsState => ({
  scanned: flag(raw, "scanned"),
  tailnet: Array.isArray(raw.tailnet) ? list(raw, "tailnet").map(toMachine) : null,
  vpns: list(raw, "vpns").map(toVpn),
  systemVpns: list(raw, "system_vpns").map((item) => ({
    name: text(item, "name") ?? "",
    kind: text(item, "kind") ?? "",
    connected: flag(item, "connected"),
  })),
  tools: toTool(record(raw, "tools")),
  tunnelTools: toTool(record(raw, "tunnel_tools")),
  hosts: list(raw, "hosts").map(toHost),
  keys: list(raw, "keys").map(toKey),
  tunnels: list(raw, "tunnels").map(toTunnel),
  ports: list(raw, "ports").map(toPort),
});

export const toConnectionFailure = (raw: unknown): ConnectionFailure | null => {
  if (!raw || typeof raw !== "object") return null;
  const reason = text(raw as Wire, "reason");
  return reason ? { reason, detail: text(raw as Wire, "detail") ?? "" } : null;
};

const REASON_KEYS: Record<string, string> = {
  missing: "DATABASE_REASON_MISSING",
  invalid: "DEVICE_REASON_INVALID",
  connect: "DEVICE_REASON_CONNECT",
  auth: "CONNECTION_REASON_AUTH",
  proxy: "CONNECTION_REASON_PROXY",
  start: "CONNECTION_REASON_START",
  tools: "VPN_TOOLS_MISSING",
  tunnel_tools: "TUNNEL_TOOLS_MISSING",
  tunnel: "TUNNEL_REASON_START",
  tunnel_limit: "TUNNEL_REASON_LIMIT",
  port: "TUNNEL_REASON_PORT",
  own_port: "TUNNEL_REASON_OWN_PORT",
  install: "DEVICE_REASON_INSTALL",
  passphrase: "SSH_KEY_REASON_PASSPHRASE",
  not_key: "SSH_KEY_REASON_NOT_KEY",
  denied: "FILES_REASON_DENIED",
  files: "FILES_REASON_FAILED",
};

const WITHOUT_DETAIL = new Set(["missing", "denied", "auth", "tools", "tunnel_tools", "tunnel_limit", "port", "own_port", "passphrase", "not_key"]);

export const HOST_KEY_CHANGED = "host_key";

export const connectionFailureText = (failure: ConnectionFailure | null, host = ""): string => {
  if (!failure) return t("CONNECTION_ERROR");
  if (failure.reason === HOST_KEY_CHANGED) return t("SSH_KEY_CHANGED", host, failure.detail);
  const key = REASON_KEYS[failure.reason];
  const detail = WITHOUT_DETAIL.has(failure.reason) ? "" : failureDetail(failure.detail);
  return [key ? t(key) : "", detail].filter(Boolean).join("\n") || t("CONNECTION_ERROR");
};
