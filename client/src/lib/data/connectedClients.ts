import { APP_VERSION, DEVELOP_BUILD } from "./build";
import { MILLIS_PER_SECOND } from "./time";
import { platformName, systemName, type SystemName } from "$lib/platform";
import { store } from "$lib/platform/storage";

export type ClientNetwork = "same" | "tailnet" | "lan" | "internet";

export interface ConnectedClient {
  id: string | null;
  web: boolean;
  system: SystemName | null;
  name: string | null;
  version: string | null;
  address: string;
  network: ClientNetwork | null;
  since: number;
  environment: string | null;
  project: string | null;
  chats: number | null;
  working: number | null;
  models: string[];
  simple: boolean | null;
}

const NETWORKS: readonly ClientNetwork[] = ["same", "tailnet", "lan", "internet"];

const countOf = (value: unknown): number | null => (typeof value === "number" ? value : null);

const CLIENT_KEY = "client";

const keptClientId = (): string => {
  const kept = store.get(CLIENT_KEY, "");
  if (kept) return kept;
  const created = crypto.randomUUID();
  store.set(CLIENT_KEY, created);
  return created;
};

export const CLIENT_ID = keptClientId();

export const MOBILE_SYSTEMS: ReadonlySet<SystemName> = new Set(["android", "ios"]);

const DEVELOP = "dev";

export const listSocketPath = () =>
  `/list/ws?${new URLSearchParams({
    client: CLIENT_ID,
    platform: platformName(),
    system: systemName(),
    version: APP_VERSION,
    ...(DEVELOP_BUILD && { build: DEVELOP }),
  })}`;

export const parseClients = (raw: unknown): ConnectedClient[] =>
  (Array.isArray(raw) ? (raw as Record<string, unknown>[]) : []).map((client) => ({
    id: typeof client.id === "string" ? client.id : null,
    web: client.web === true,
    system: typeof client.system === "string" ? (client.system as SystemName) : null,
    name: typeof client.name === "string" ? client.name : null,
    version: typeof client.version === "string" ? client.version : null,
    address: String(client.address ?? ""),
    network: NETWORKS.find((network) => network === client.network) ?? null,
    since: Number(client.since ?? 0) * MILLIS_PER_SECOND,
    environment: typeof client.environment === "string" ? client.environment : null,
    project: typeof client.project === "string" ? client.project : null,
    chats: countOf(client.chats),
    working: countOf(client.working),
    models: Array.isArray(client.models) ? client.models.filter((model): model is string => typeof model === "string") : [],
    simple: typeof client.simple === "boolean" ? client.simple : null,
  }));
