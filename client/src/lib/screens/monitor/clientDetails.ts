import { APP_VERSION } from "$lib/data/build";
import { compareVersions, satisfies } from "$lib/data/compat";
import { CLIENT_ID, type ClientNetwork, type ConnectedClient } from "$lib/data/connectedClients";
import { formatDuration, joined } from "$lib/data/format";
import { serverStatus } from "$lib/data/serverStatus.svelte";
import { formatRecent } from "$lib/data/time";
import { t } from "$lib/i18n/index.svelte";
import { line, section, type InfoSection } from "$lib/ui/infoSections";

const NETWORK_LABELS: Record<ClientNetwork, string> = {
  same: "SERVER_CLIENT_NETWORK_SAME",
  lan: "SERVER_CLIENT_NETWORK_LAN",
  tailnet: "MODE_TAILNET",
  internet: "SERVER_CLIENT_NETWORK_INTERNET",
};

export const clientTitle = (client: ConnectedClient): string =>
  joined(client.name ?? t("SERVER_CLIENT_UNKNOWN"), client.id === CLIENT_ID && t("SERVER_CLIENT_THIS"));

const versionNote = (version: string): string => {
  if (!satisfies(version, serverStatus.version?.supportedApp)) return t("COMPAT_APP_OUTDATED");
  const latest = serverStatus.release?.tag.replace(/^v/, "") ?? APP_VERSION;
  return compareVersions(latest, version) > 0 ? t("APP_UPDATE_AVAILABLE") : t("SERVER_CLIENT_CURRENT");
};

export const clientSections = (client: ConnectedClient, projectName: (key: string) => string): InfoSection[] => [
  ...section("SERVER_CLIENT_CONNECTION", [
    line("SERVER_CLIENT_ADDRESS", client.address),
    line("NETWORK", client.network && t(NETWORK_LABELS[client.network])),
    line("SERVER_CLIENT_SINCE", joined(formatRecent(client.since), formatDuration(Date.now() - client.since))),
    line("VERSION", client.version && joined(client.version, versionNote(client.version))),
  ]),
  ...section("SERVER_CLIENT_LOCKS", [
    line("ENVIRONMENT", client.environment),
    line("PROJECT", client.project && projectName(client.project)),
  ]),
  ...section("SERVER_CLIENT_ACTIVITY", [
    line("SERVER_CLIENT_CHATS", client.chats),
    line("WORKING", client.chats === null ? null : client.working),
    line("SERVER_CLIENT_MODELS", joined(...client.models)),
    line("SIMPLE_MODE", client.simple === null ? null : t(client.simple ? "YES" : "NO")),
  ]),
];
