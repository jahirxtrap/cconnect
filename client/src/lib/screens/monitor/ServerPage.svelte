<script lang="ts">
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import Clock from "@lucide/svelte/icons/clock";
  import Lock from "@lucide/svelte/icons/lock";
  import Monitor from "@lucide/svelte/icons/monitor";
  import ScrollText from "@lucide/svelte/icons/scroll-text";
  import Server from "@lucide/svelte/icons/server";
  import { screenFor } from "$lib/app/screens";
  import { openChatList } from "$lib/data/chatList.svelte";
  import { CLIENT_ID, MOBILE_SYSTEMS, type ConnectedClient } from "$lib/data/connectedClients";
  import { formatSeconds, joined } from "$lib/data/format";
  import { judgeKey } from "$lib/data/keyGate.svelte";
  import { projectLabel } from "$lib/data/models";
  import { securityKeys } from "$lib/data/securityKeys.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { serverUpdates } from "$lib/data/serverUpdate.svelte";
  import { formatRecent } from "$lib/data/time";
  import { plural, t } from "$lib/i18n/index.svelte";
  import ServerVersion from "$lib/screens/settings/ServerVersion.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { RUN_MODE_LABELS } from "$lib/services/localServer.svelte";
  import { systemApi, type SystemInfo } from "$lib/services/systemApi";
  import ClaudeIcon from "$lib/ui/ClaudeIcon.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import SecurityKeyDialog from "$lib/ui/SecurityKeyDialog.svelte";
  import ServerDot from "$lib/ui/ServerDot.svelte";
  import { viewportScrollbar } from "$lib/ui/scrollbar";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import TrailingIcon from "$lib/ui/TrailingIcon.svelte";
  import { clientTitle } from "./clientDetails";
  import ClientDetailsDialog from "./ClientDetailsDialog.svelte";
  import { ERROR_LEVELS, monitor } from "./monitor.svelte";

  interface Props {
    info: SystemInfo;
    onLogs: () => void;
  }

  const { info, onLogs }: Props = $props();

  const version = $derived(serverStatus.version);
  const list = $derived(openChatList(backend.active));
  const clients = $derived(list?.clients ?? []);
  const projectName = (projectKey: string) => {
    const project = list?.projects.find((item) => item.projectKey === projectKey);
    return project ? projectLabel(project) : projectKey;
  };
  let detail = $state<ConnectedClient | null>(null);
  const shownDetail = $derived(detail && (clients.find((client) => client.id !== null && client.id === detail?.id) ?? detail));
  const modeKey = $derived(version?.exposeMode ? RUN_MODE_LABELS[version.exposeMode] : undefined);
  const errors = $derived(monitor.logs.filter((entry) => ERROR_LEVELS.has(entry.level)).length);
  let unlocking = $state(false);
  let rejected = $state(false);

  const unlock = async (key: string) => {
    const profile = backend.active;
    const result = await systemApi.checkKey(key);
    judgeKey(profile, key, result);
    if (!result.ok) {
      rejected = true;
      return;
    }
    securityKeys.setFor(profile, key);
    unlocking = false;
    rejected = false;
  };

  const clientIcon = (client: ConnectedClient) =>
    client.web
      ? screenFor("browser").icon
      : client.system && MOBILE_SYSTEMS.has(client.system)
        ? screenFor("devices").icon
        : Monitor;

  $effect(() => {
    void backend.activeId;
    serverUpdates.ensure();
  });
</script>

<div {@attach viewportScrollbar} class="rounded-viewport min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-(--page-inset) pb-(--page-inset)">
  <SettingsGroup label={t("SERVER_STATE")}>
    {#snippet labelTrailing()}
      <ServerDot />
    {/snippet}
    <ServerVersion ready={!!version} />
    {#if info.serverStarted}
      <PreferenceRow
        icon={Clock}
        title={t("SERVER_RUNNING")}
        summary={joined(formatRecent(info.serverStarted), formatSeconds(info.serverUptime))}
      />
    {/if}
    {#if modeKey || version?.publicUrl}
      <PreferenceRow icon={Server} title={t("RUN_MODE")} summary={joined(modeKey && t(modeKey), version?.publicUrl)} />
    {/if}
    <PreferenceRow
      icon={ClaudeIcon}
      title={t("CLAUDE_CODE")}
      summary={joined(version?.cliVersion, version?.sdkVersion && `${t("SDK")} ${version.sdkVersion}`)}
    />
  </SettingsGroup>

  {#if clients.length || list?.clientsLocked}
    <SettingsGroup label={t("SERVER_CLIENTS")}>
      {#each clients as client}
        <PreferenceRow
          icon={clientIcon(client)}
          title={clientTitle(client)}
          accent={client.id === CLIENT_ID}
          summary={joined(client.version, formatRecent(client.since))}
          onclick={() => (detail = client)}
        />
      {/each}
      {#if list?.clientsLocked}
        <PreferenceRow icon={Lock} title={t("LOCKED")} summary={t("SERVER_CLIENTS_OTHERS")} onclick={() => (unlocking = true)} />
      {/if}
    </SettingsGroup>
  {/if}

  <SettingsGroup label={t("LOGS")}>
    <PreferenceRow
      icon={ScrollText}
      title={t("SERVER_LOGS")}
      summary={errors ? plural("ERRORS_COUNT", errors) : null}
      onclick={onLogs}
    >
      {#snippet trailing()}
        <TrailingIcon icon={ChevronRight} />
      {/snippet}
    </PreferenceRow>
  </SettingsGroup>
</div>

{#if shownDetail}
  <ClientDetailsDialog client={shownDetail} {projectName} onDismiss={() => (detail = null)} />
{/if}

{#if unlocking}
  <SecurityKeyDialog
    {rejected}
    onConfirm={(key) => void unlock(key)}
    onDismiss={() => {
      unlocking = false;
      rejected = false;
    }}
  />
{/if}
