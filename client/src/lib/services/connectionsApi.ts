import {
  toConnectionFailure,
  toConnectionsState,
  type ConnectionFailure,
  type ConnectionsState,
  type TunnelKind,
} from "$lib/data/connectionModels";
import { judgeKey } from "$lib/data/keyGate.svelte";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import type { Profile } from "./backend.svelte";
import { createHttp, outcomeOf, type HttpResult, type Outcome } from "./http";
import type { TerminalInfo } from "./terminalApi";

type Wire = Record<string, unknown>;

export type ConnectionOutcome<T> = Outcome<T, ConnectionFailure>;

export interface HostFields {
  id: string | null;
  name: string;
  host: string;
  port: number;
  user: string;
  password: string | null;
  keyId: string | null;
  vpnId: string | null;
  claude: boolean;
  trust: boolean;
}

export interface VpnFields {
  name: string;
  config: string | null;
  claude: boolean;
}

export interface KeyImportFields {
  name: string;
  private_key: string;
  path: string;
  passphrase: string;
}

const outcome = <T>(result: HttpResult<Wire>, parse: (data: Wire) => T): ConnectionOutcome<T> =>
  outcomeOf(result, parse, toConnectionFailure);

const segment = (id: string) => encodeURIComponent(id);

const TUNNEL_ROUTES: Record<TunnelKind, string> = {
  public: "/connections/public-tunnels",
  ssh: "/connections/tunnels",
  database: "/connections/database-tunnels",
};

export const createConnectionsApi = (profile: () => Profile) => {
  const keyed = (key: string) => createHttp(profile, () => securityKeys.headers(key));
  const changed = async (key: string, method: string, path: string, body?: unknown): Promise<ConnectionOutcome<ConnectionsState>> =>
    outcome(await keyed(key).call<Wire>(method, path, undefined, body ?? {}), toConnectionsState);
  const vpn = (id: string) => `/connections/vpns/${segment(id)}`;
  const host = (id: string) => `/connections/hosts/${segment(id)}`;

  return {
    async state(key: string): Promise<ConnectionOutcome<ConnectionsState>> {
      const target = profile();
      const result = await keyed(key).call<Wire>("GET", "/connections");
      judgeKey(target, key, result);
      return outcome(result, toConnectionsState);
    },

    installTools: (key: string) => changed(key, "POST", "/connections/tools/install"),

    installTunnelTools: (key: string) => changed(key, "POST", "/connections/tunnel-tools/install"),

    async vpnConfig(path: string, key: string): Promise<ConnectionOutcome<string>> {
      return outcome(await keyed(key).call<Wire>("GET", "/connections/vpn-config", { path }), (data) =>
        typeof data.config === "string" ? data.config : "",
      );
    },

    addVpn: (fields: VpnFields, key: string) => changed(key, "POST", "/connections/vpns", fields),

    updateVpn: (id: string, fields: VpnFields, key: string) => changed(key, "PATCH", vpn(id), fields),

    removeVpn: (id: string, key: string) => changed(key, "DELETE", vpn(id)),

    connectVpn: (id: string, key: string) => changed(key, "POST", `${vpn(id)}/connect`),

    disconnectVpn: (id: string, key: string) => changed(key, "POST", `${vpn(id)}/disconnect`),

    createKey: (name: string, key: string) => changed(key, "POST", "/connections/keys", { name }),

    importKey: (fields: KeyImportFields, key: string) => changed(key, "POST", "/connections/keys/import", fields),

    removeKey: (id: string, key: string) => changed(key, "DELETE", `/connections/keys/${segment(id)}`),

    saveHost: (fields: HostFields, key: string) =>
      changed(key, "PUT", "/connections/hosts", {
        id: fields.id,
        name: fields.name,
        host: fields.host,
        port: fields.port,
        user: fields.user,
        password: fields.password,
        key_id: fields.keyId,
        vpn_id: fields.vpnId,
        claude: fields.claude,
        trust: fields.trust,
      }),

    removeHost: (id: string, key: string) => changed(key, "DELETE", host(id)),

    async hostPassword(id: string, key: string): Promise<ConnectionOutcome<string>> {
      return outcome(await keyed(key).call<Wire>("GET", `${host(id)}/password`), (data) =>
        typeof data.password === "string" ? data.password : "",
      );
    },

    async openTerminal(id: string, cols: number, rows: number, key: string): Promise<ConnectionOutcome<TerminalInfo>> {
      return outcome(await keyed(key).call<Wire>("POST", `${host(id)}/terminal`, undefined, { cols, rows }), (data) => data as unknown as TerminalInfo);
    },

    async home(id: string, key: string): Promise<ConnectionOutcome<string>> {
      return outcome(await keyed(key).call<Wire>("GET", `${host(id)}/home`), (data) => (typeof data.path === "string" ? data.path : ""));
    },

    stopPort: (port: number, key: string) => changed(key, "DELETE", `/connections/ports/${port}`),

    openPublicTunnel: (port: number, key: string) => changed(key, "POST", "/connections/public-tunnels", { port }),

    closeTunnel: (kind: TunnelKind, id: string, key: string) => changed(key, "DELETE", `${TUNNEL_ROUTES[kind]}/${segment(id)}`),
  };
};

export type ConnectionsApi = ReturnType<typeof createConnectionsApi>;
