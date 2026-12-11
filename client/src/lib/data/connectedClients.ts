import { APP_VERSION } from "./build";
import { MILLIS_PER_SECOND } from "./time";
import { platformName, systemName, type SystemName } from "$lib/platform";

export interface ConnectedClient {
  id: string | null;
  web: boolean;
  system: SystemName | null;
  name: string | null;
  version: string | null;
  address: string;
  since: number;
  environment: string | null;
  project: string | null;
}

export const CLIENT_ID = crypto.randomUUID();

export const MOBILE_SYSTEMS: ReadonlySet<SystemName> = new Set(["android", "ios"]);

export const listSocketPath = () =>
  `/list/ws?${new URLSearchParams({ client: CLIENT_ID, platform: platformName(), system: systemName(), version: APP_VERSION })}`;

export const parseClients = (raw: unknown): ConnectedClient[] =>
  (Array.isArray(raw) ? (raw as Record<string, unknown>[]) : []).map((client) => ({
    id: typeof client.id === "string" ? client.id : null,
    web: client.web === true,
    system: typeof client.system === "string" ? (client.system as SystemName) : null,
    name: typeof client.name === "string" ? client.name : null,
    version: typeof client.version === "string" ? client.version : null,
    address: String(client.address ?? ""),
    since: Number(client.since ?? 0) * MILLIS_PER_SECOND,
    environment: typeof client.environment === "string" ? client.environment : null,
    project: typeof client.project === "string" ? client.project : null,
  }));
