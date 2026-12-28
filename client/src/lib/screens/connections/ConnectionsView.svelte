<script lang="ts">
  import ArrowLeftRight from "@lucide/svelte/icons/arrow-left-right";
  import Copy from "@lucide/svelte/icons/copy";
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import EthernetPort from "@lucide/svelte/icons/ethernet-port";
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import FileKey from "@lucide/svelte/icons/file-key";
  import Folder from "@lucide/svelte/icons/folder";
  import Globe from "@lucide/svelte/icons/globe";
  import KeyRound from "@lucide/svelte/icons/key-round";
  import Network from "@lucide/svelte/icons/network";
  import Pencil from "@lucide/svelte/icons/pencil";
  import Plug from "@lucide/svelte/icons/plug";
  import Plus from "@lucide/svelte/icons/plus";
  import Power from "@lucide/svelte/icons/power";
  import Server from "@lucide/svelte/icons/server";
  import Shield from "@lucide/svelte/icons/shield";
  import SquareTerminal from "@lucide/svelte/icons/square-terminal";
  import Trash from "@lucide/svelte/icons/trash";
  import Unplug from "@lucide/svelte/icons/unplug";
  import Waypoints from "@lucide/svelte/icons/waypoints";
  import { untrack, type Snippet } from "svelte";
  import WireGuard from "~icons/devicon/wireguard";
  import { navigation } from "$lib/app/navigation.svelte";
  import {
    connectionFailureText,
    toolMissing,
    TUNNEL_BY_CLAUDE,
    type ConnectionsState,
    type HostKeyQuestion,
    type ListeningPort,
    type ServerSshHost,
    type ServerSshKey,
    type ServerVpn,
    type TailnetMachine,
    type Tunnel,
  } from "$lib/data/connectionModels";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { formatList, joined } from "$lib/data/format";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { sessionLabelOf } from "$lib/data/models";
  import { paneSections } from "$lib/data/paneSections";
  import { securityKeys } from "$lib/data/securityKeys.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { sshAddress } from "$lib/data/sshStore.svelte";
  import { osIcon } from "$lib/design/osIcons";
  import { t } from "$lib/i18n/index.svelte";
  import { isTauri, openExternal } from "$lib/platform";
  import { copyText } from "$lib/platform/clipboard";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import EnvironmentDialog from "$lib/screens/settings/EnvironmentDialog.svelte";
  import { backend, blankEnvironment, pinnedProfile, type EnvironmentProfile } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import { createConnectionsApi, type ConnectionOutcome } from "$lib/services/connectionsApi";
  import { serverPorts, type DevicePort } from "$lib/services/serverPorts.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import AlertTip from "$lib/ui/AlertTip.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import ConnectionError from "$lib/ui/ConnectionError.svelte";
  import CopyButton from "$lib/ui/CopyButton.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import PaneSection from "$lib/ui/PaneSection.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import ScrollCard from "$lib/ui/ScrollCard.svelte";
  import SecurityKeyDialog from "$lib/ui/SecurityKeyDialog.svelte";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import HostDialog from "./HostDialog.svelte";
  import HostFiles from "./HostFiles.svelte";
  import HostKeyDialog from "./HostKeyDialog.svelte";
  import { HostBrowsing, hostViews } from "./hostViews.svelte";
  import KeyCreateDialog from "./KeyCreateDialog.svelte";
  import KeyImportDialog from "./KeyImportDialog.svelte";
  import PortDialog from "./PortDialog.svelte";
  import PublicTunnelDialog from "./PublicTunnelDialog.svelte";
  import ToolRow from "./ToolRow.svelte";
  import VpnDialog from "./VpnDialog.svelte";

  const LIST_FRAME = "flex-1 rounded-panel";
  const ADD_MENU = "add";
  const SSH_PREFIX = "ssh-";
  const SECURE_PREFIX = "https://";
  const ANY_PORT = 0;

  const localAddress = (port: number) => `http://localhost:${port}`;

  const own = pinnedProfile();
  const profile = $derived(own());
  const api = createConnectionsApi(own);
  const gate = new KeyGate();

  let menuId = $state<string | null>(null);
  let failed = $state<{ text: string; on: ConnectionsState | null } | null>(null);
  let unlocking = $state(false);
  let rejected = $state(false);
  let addingHost = $state(false);
  let hostPreset = $state<{ name: string; host: string } | null>(null);
  let editingHost = $state<ServerSshHost | null>(null);
  let deletingHost = $state<ServerSshHost | null>(null);
  let editingVpn = $state<ServerVpn | "new" | null>(null);
  let creatingKey = $state(false);
  let importingKey = $state(false);
  let openingPort = $state(false);
  let openingTunnel = $state<{ port: number | null } | null>(null);
  let stoppingPort = $state<ListeningPort | null>(null);
  let reaching = $state(false);
  let trusting = $state<HostKeyQuestion | null>(null);
  let deletingVpn = $state<ServerVpn | null>(null);
  let deletingKey = $state<ServerSshKey | null>(null);
  let addingEnvironment = $state<EnvironmentProfile | null>(null);

  const snapshot = $derived(connections.stateOf(profile));
  const listed = $derived(snapshot !== null);
  const locked = $derived(securityKeys.unlocked(profile) === false);
  const unavailable = $derived(serverStatus.unavailable);
  const devicePorts = $derived(serverPorts.of(profile));
  const machines = $derived(snapshot?.tailnet ?? null);
  const tailnetShown = $derived(!!machines?.length);
  const toolsMissing = $derived(toolMissing(snapshot?.tools));
  const vpnShown = $derived(!!snapshot && (toolsMissing || snapshot.vpns.length > 0 || snapshot.systemVpns.length > 0));
  const hosts = $derived(snapshot?.hosts ?? []);
  const keys = $derived(snapshot?.keys ?? []);
  const tunnelCount = $derived((snapshot?.tunnels.length ?? 0) + devicePorts.length);
  const hostNames = $derived(new Map(hosts.map((host) => [host.id, host.name])));
  const ports = $derived(snapshot?.ports ?? []);
  const empty = $derived(!tailnetShown && !vpnShown && !hosts.length && !keys.length && !tunnelCount && !ports.length);
  const failure = $derived(failed && failed.on === snapshot ? failed.text : null);
  const opened = $derived(connections.openedOf(profile));
  const openedHost = $derived(connections.openedHostOf(profile));
  const browsing = $derived(hostViews.of(profile));
  const chats = $derived(chatListFor(profile));

  $effect(() => {
    if (!snapshot && !unavailable) void connections.refresh(profile);
  });

  $effect(() => {
    if (listed && !locked) return connections.connect(profile);
  });

  $effect(() => {
    void serverPorts.refresh();
  });

  $effect(() => {
    if (opened && !openedHost) untrack(() => connections.open(profile, null));
  });

  $effect(() => {
    if (browsing && snapshot && !hosts.some((host) => host.id === browsing.host.id)) untrack(() => hostViews.show(profile, null));
  });

  $effect(() =>
    openedHost
      ? navigation.intercept(() => {
          connections.open(profile, null);
          return true;
        })
      : undefined,
  );

  const run = async (action: (key: string) => Promise<ConnectionOutcome<ConnectionsState>>) => {
    menuId = null;
    failed = null;
    const result = await gate.run(action, profile);
    if (result.ok) connections.adopt(profile, result.value);
    else if (!keyRefused(result)) failed = { text: connectionFailureText(result.failure), on: snapshot };
  };

  const askKey = () => {
    rejected = false;
    unlocking = true;
  };

  const unlock = async (key: string) => {
    if (!(await connections.refresh(profile, key))) {
      rejected = true;
      return;
    }
    securityKeys.setFor(profile, key);
    unlocking = false;
    rejected = false;
  };

  const addHost = (preset: { name: string; host: string } | null) => {
    menuId = null;
    hostPreset = preset;
    addingHost = true;
  };

  const inEnvironments = (machine: TailnetMachine) =>
    backend.environments.some((item) => item.host === machine.dns || item.host === machine.address);

  const environmentFor = (machine: TailnetMachine): EnvironmentProfile => {
    const url = new URL(machine.cconnect?.url ?? "");
    const secure = url.protocol === "https:";
    return { ...blankEnvironment(), name: machine.name, kind: secure ? "https" : "http", host: url.hostname, port: url.port ? Number(url.port) : null };
  };

  const machineSubtitle = (machine: TailnetMachine) =>
    joined(
      machine.address,
      machine.own && t("THIS_SERVER"),
      machine.cconnect && `CConnect ${machine.cconnect.version}`,
      !machine.own && inEnvironments(machine) && t("IN_ENVIRONMENTS"),
      !machine.online && t("DEVICE_DISCONNECTED"),
    );

  const hostSubtitle = (host: ServerSshHost) => {
    const vpn = host.vpnId ? snapshot?.vpns.find((item) => item.id === host.vpnId) : null;
    return joined(sshAddress(host), vpn && t("SSH_THROUGH_VPN", vpn.name));
  };

  const vpnSubtitle = (vpn: ServerVpn) =>
    joined("WireGuard", vpn.address, t(vpn.connected ? "VPN_CONNECTED" : "VPN_DISCONNECTED"));

  const keySubtitle = (key: ServerSshKey) =>
    joined(key.algorithm.replace(SSH_PREFIX, "").toUpperCase(), key.hosts.length ? t("IN_USE_BY", formatList(key.hosts.map((host) => t("QUOTED_NAME", host)))) : t("SSH_KEY_UNUSED"));

  const tunnelSubtitle = (tunnel: Tunnel) =>
    joined(
      t("SERVER"),
      tunnel.local !== tunnel.port && t("PORT_NUMBER", tunnel.local),
      t("TUNNEL_VIA", tunnel.kind === "ssh" ? (hostNames.get(tunnel.hostId ?? "") ?? "") : (tunnel.via ?? "")),
      tunnel.kind === "database" ? tunnel.name : tunnel.openedBy === TUNNEL_BY_CLAUDE && t("TUNNEL_BY_CLAUDE"),
    );

  const publicSubtitle = (tunnel: Tunnel) =>
    joined(
      t("SERVER_CLIENT_NETWORK_INTERNET"),
      tunnel.url?.replace(SECURE_PREFIX, "") ?? t("CONNECTING"),
      tunnel.openedBy === TUNNEL_BY_CLAUDE && t("TUNNEL_BY_CLAUDE"),
    );

  const portSubtitle = (port: DevicePort) =>
    joined(t("BROWSER_SIDE_DEVICE"), port.local !== port.server && t("PORT_NUMBER", port.local));

  const serverPort = (port: number) => `${profile?.name ?? ""}:${port}`;

  const closeTunnel = (tunnel: Tunnel) => run((key) => api.closeTunnel(tunnel.kind, tunnel.id, key));

  const closePort = async (port: DevicePort) => {
    failed = null;
    await serverPorts.close(port.local);
  };

  const listeningSubtitle = (port: ListeningPort) =>
    joined(
      t("PORT_NUMBER", port.port),
      port.network && t("SERVER_CLIENT_NETWORK_LAN"),
      port.chat && t("OPENED_BY", t("QUOTED_NAME", sessionLabelOf(chats?.sessions, port.chat))),
    );

  const exposed = (port: number) => !!snapshot?.tunnels.some((tunnel) => tunnel.kind === "public" && tunnel.port === port);

  const openHere = async (port: number) => {
    failed = null;
    const here = connections.onServer(profile) ? port : devicePorts.find((item) => item.server === port)?.local;
    if (here !== undefined) return openExternal(localAddress(here));
    try {
      const bound = await serverPorts.open(profile, port, port).catch(() => serverPorts.open(profile, port, ANY_PORT));
      paneSections.show("tunnels", true);
      openExternal(localAddress(bound));
    } catch (error) {
      failed = { text: String(error), on: snapshot };
    }
  };

  const openTunnel = (port: number | null) => {
    menuId = null;
    openingTunnel = { port };
  };

  const openFiles = async (host: ServerSshHost) => {
    menuId = null;
    failed = null;
    reaching = true;
    const target = profile;
    const found = await connections.reach(
      target,
      host,
      (fingerprint) => new Promise((answer) => (trusting = { host, fingerprint, answer })),
      (hosted, key) => hosted.home(host.id, key),
    );
    reaching = false;
    if (found?.ok) hostViews.show(target, new HostBrowsing(target, host, found.value));
    else if (found) failed = { text: connectionFailureText(found.failure, host.host), on: snapshot };
  };
</script>

{#snippet more(id: string, items: Snippet)}
  <PopupMenu open={menuId === id} onOpenChange={(open) => (menuId = open ? id : null)} label={t("MORE_OPTIONS")} align="end">
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} tooltip={false} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    {@render items()}
  </PopupMenu>
{/snippet}

{#snippet headerActions()}
  {#if failure}
    <AlertTip label={t("TOOL_FAILED")} text={failure} onSeen={() => (failed = null)} />
  {/if}
  {#if snapshot && !locked}
    <PopupMenu open={menuId === ADD_MENU} onOpenChange={(open) => (menuId = open ? ADD_MENU : null)} label={t("ADD")} align="end">
      {#snippet triggerChild(props)}
        <TooltipIconButton label={t("ADD")} tooltip={false} needsServer {...props}>
          <Plus />
        </TooltipIconButton>
      {/snippet}
      <MenuItem icon={Network} text={t("ADD_SSH_HOST")} onclick={() => addHost(null)} />
      <MenuItem icon={Shield} text={t("ADD_VPN")} onclick={() => ((menuId = null), (editingVpn = "new"))} />
      <MenuItem icon={KeyRound} text={t("CREATE_SSH_KEY")} onclick={() => ((menuId = null), (creatingKey = true))} />
      <MenuItem icon={FileKey} text={t("IMPORT_SSH_KEY")} onclick={() => ((menuId = null), (importingKey = true))} />
      {#if isTauri && !connections.onServer(profile)}
        <MenuItem icon={ArrowLeftRight} text={t("OPEN_SERVER_PORT")} onclick={() => ((menuId = null), (openingPort = true))} />
      {/if}
      {#if snapshot.tunnelTools.supported}
        <MenuItem icon={Globe} text={t("OPEN_PUBLIC_TUNNEL")} onclick={() => openTunnel(null)} />
      {/if}
    </PopupMenu>
  {/if}
{/snippet}

{#snippet unlockAction()}
  <ActionButton text={t("UNLOCK")} onclick={askKey} />
{/snippet}

{#snippet tailnetRows(list: TailnetMachine[])}
  {#each list as machine (machine.dns)}
    {const OsIcon = $derived(osIcon(machine.os))}
    <ListRow title={machine.name} subtitle={machineSubtitle(machine)} dim={!machine.online}>
      {#snippet leading()}
        {#if OsIcon}
          <OsIcon class="size-4.5 shrink-0" aria-hidden="true" />
        {:else}
          <Server size={18} class="shrink-0 text-on-surface-variant" />
        {/if}
      {/snippet}
      {#snippet trailing()}
        {#if machine.own}
          <CopyButton copy={machine.dns} />
        {:else if machine.online}
          {#snippet machineItems()}
            <MenuItem icon={Copy} text={t("COPY")} description={machine.dns} onclick={() => ((menuId = null), void copyText(machine.dns))} />
            <MenuItem icon={Network} text={t("ADD_TO_SSH_HOSTS")} onclick={() => addHost({ name: machine.name, host: machine.dns })} />
            {#if machine.cconnect && !inEnvironments(machine)}
              <MenuItem
                icon={Server}
                text={t("ADD_TO_ENVIRONMENTS")}
                onclick={() => ((menuId = null), (addingEnvironment = environmentFor(machine)))}
              />
            {/if}
          {/snippet}
          {@render more(`machine:${machine.dns}`, machineItems)}
        {/if}
      {/snippet}
    </ListRow>
  {/each}
{/snippet}

{#snippet vpnRows()}
  {#if toolsMissing && snapshot}
    <ToolRow icon={Shield} title={t("VPN_TOOLS_MISSING")} tool={snapshot.tools} onInstall={() => void run((key) => api.installTools(key))} />
  {/if}
  {#each snapshot?.vpns ?? [] as vpn (vpn.id)}
    <ListRow title={vpn.name} subtitle={vpnSubtitle(vpn)} dim={!vpn.connected}>
      {#snippet leading()}
        <WireGuard class="size-4.5 shrink-0" aria-hidden="true" />
      {/snippet}
      {#snippet trailing()}
        {#snippet vpnItems()}
          {#if vpn.connected}
            <MenuItem icon={Unplug} text={t("DISCONNECT")} onclick={() => void run((key) => api.disconnectVpn(vpn.id, key))} />
          {:else}
            <MenuItem
              icon={Plug}
              text={t("CONNECT")}
              enabled={!toolsMissing}
              onclick={() => void run((key) => api.connectVpn(vpn.id, key))}
            />
          {/if}
          <MenuItem icon={Pencil} text={t("EDIT")} onclick={() => ((menuId = null), (editingVpn = vpn))} />
          <MenuItem icon={Trash} danger text={t("DELETE")} onclick={() => ((menuId = null), (deletingVpn = vpn))} />
        {/snippet}
        {@render more(`vpn:${vpn.id}`, vpnItems)}
      {/snippet}
    </ListRow>
  {/each}
  {#each snapshot?.systemVpns ?? [] as vpn (vpn.name)}
    <ListRow
      icon={Shield}
      iconClass="text-on-surface-variant"
      title={vpn.name}
      subtitle={joined(t("VPN_SYSTEM"), vpn.kind !== vpn.name && vpn.kind, t(vpn.connected ? "VPN_CONNECTED" : "VPN_DISCONNECTED"))}
      dim={!vpn.connected}
    />
  {/each}
{/snippet}

{#snippet hostRows()}
  {#each hosts as host (host.id)}
    {const OsIcon = $derived(osIcon(host.os))}
    <ListRow title={host.name} subtitle={hostSubtitle(host)} onclick={() => connections.open(profile, host.id)}>
      {#snippet leading()}
        {#if OsIcon}
          <OsIcon class="size-4.5 shrink-0" aria-hidden="true" />
        {:else}
          <SquareTerminal size={18} class="shrink-0 text-on-surface-variant" />
        {/if}
      {/snippet}
      {#snippet trailing()}
        {#snippet hostItems()}
          <MenuItem icon={Folder} text={t("FILES")} enabled={!reaching} needsServer onclick={() => void openFiles(host)} />
          <MenuItem icon={Pencil} text={t("EDIT")} onclick={() => ((menuId = null), (editingHost = host))} />
          <MenuItem icon={Trash} danger text={t("DELETE")} onclick={() => ((menuId = null), (deletingHost = host))} />
        {/snippet}
        {@render more(`host:${host.id}`, hostItems)}
      {/snippet}
    </ListRow>
  {/each}
{/snippet}

{#snippet keyRows()}
  {#each keys as key (key.id)}
    <ListRow icon={KeyRound} iconClass="text-on-surface-variant" title={key.name} subtitle={keySubtitle(key)}>
      {#snippet trailing()}
        <CopyButton copy={key.publicKey} label={t("COPY_PUBLIC_KEY")} />
        {#snippet keyItems()}
          <MenuItem icon={Trash} danger text={t("DELETE")} onclick={() => ((menuId = null), (deletingKey = key))} />
        {/snippet}
        {@render more(`key:${key.id}`, keyItems)}
      {/snippet}
    </ListRow>
  {/each}
{/snippet}

{#snippet stop(onclick: () => void)}
  <TooltipIconButton label={t("STOP")} {onclick}>
    <Power />
  </TooltipIconButton>
{/snippet}

{#snippet openLink(url: string)}
  <TooltipIconButton label={t("OPEN")} onclick={() => openExternal(url)}>
    <ExternalLink />
  </TooltipIconButton>
{/snippet}

{#snippet portRows()}
  {#each ports as port (port.port)}
    <ListRow
      icon={EthernetPort}
      iconClass="text-on-surface-variant"
      title={port.name}
      subtitle={listeningSubtitle(port)}
      onclick={isTauri || connections.onServer(profile) ? () => void openHere(port.port) : undefined}
    >
      {#snippet trailing()}
        {#snippet portItems()}
          {#if snapshot?.tunnelTools.supported}
            <MenuItem icon={Globe} text={t("OPEN_PUBLIC_TUNNEL")} enabled={!exposed(port.port)} onclick={() => openTunnel(port.port)} />
          {/if}
          <MenuItem icon={Power} danger text={t("STOP")} onclick={() => ((menuId = null), (stoppingPort = port))} />
        {/snippet}
        {@render more(`port:${port.port}`, portItems)}
      {/snippet}
    </ListRow>
  {/each}
{/snippet}

{#snippet tunnelRows()}
  {#each devicePorts as port (port.local)}
    <ListRow icon={ArrowLeftRight} iconClass="text-on-surface-variant" title={serverPort(port.server)} subtitle={portSubtitle(port)}>
      {#snippet trailing()}
        {@render openLink(localAddress(port.local))}
        {@render stop(() => void closePort(port))}
      {/snippet}
    </ListRow>
  {/each}
  {#each snapshot?.tunnels ?? [] as tunnel (`${tunnel.kind}:${tunnel.id}`)}
    {#if tunnel.kind === "public"}
      <ListRow icon={Globe} iconClass="text-on-surface-variant" title={serverPort(tunnel.port)} subtitle={publicSubtitle(tunnel)} dim={!tunnel.url}>
        {#snippet trailing()}
          {#if tunnel.url}
            <CopyButton copy={tunnel.url} />
            {@render openLink(tunnel.url)}
          {:else if tunnel.detail}
            <AlertTip label={t("TOOL_FAILED")} text={tunnel.detail} />
          {/if}
          {@render stop(() => void closeTunnel(tunnel))}
        {/snippet}
      </ListRow>
    {:else}
      <ListRow icon={ArrowLeftRight} iconClass="text-on-surface-variant" title={`${tunnel.host}:${tunnel.port}`} subtitle={tunnelSubtitle(tunnel)}>
        {#snippet trailing()}
          {@render stop(() => void closeTunnel(tunnel))}
        {/snippet}
      </ListRow>
    {/if}
  {/each}
{/snippet}

<div class="relative flex min-h-0 flex-1 flex-col">
  {#if reaching || snapshot?.tools.installing || snapshot?.tunnelTools.installing}
    <LinearProgress class="absolute inset-x-0 top-0 z-30" />
  {/if}
  {#if browsing && !openedHost}
    <HostFiles {browsing} onBack={() => hostViews.show(profile, null)} />
  {:else if !openedHost}
  <PaneHeader title={t("CONNECTIONS")} actions={headerActions} />
  <div class="flex min-h-0 flex-1 flex-col gap-2 px-(--page-inset) pb-(--page-inset)">
    {#if unavailable}
      <ServerUnavailable class="min-h-0 flex-1" />
    {:else if locked}
      <EmptyState icon={Waypoints} text={t("CONNECTIONS_LOCKED")} action={unlockAction} class="min-h-0 flex-1" />
    {:else if !snapshot && !connections.failed(profile)}
      <CenteredProgress class="min-h-0 flex-1" />
    {:else if !snapshot}
      <ConnectionError class="min-h-0 flex-1" />
    {:else if empty}
      <EmptyState icon={Waypoints} text={t("CONNECTIONS_NONE")} detail={t("CONNECTIONS_NONE_DETAIL")} class="min-h-0 flex-1" />
    {:else}
      <ScrollCard frame={LIST_FRAME} memory={`connections|${profile?.id ?? ""}`}>
        <div class="flex flex-col p-1">
          {#if machines?.length}
            <PaneSection id="tailnet" label={t("MODE_TAILSCALE")} count={machines.length}>
              {@render tailnetRows(machines)}
            </PaneSection>
          {/if}
          {#if vpnShown}
            <PaneSection id="vpns" label={t("VPN")} count={snapshot.vpns.length + snapshot.systemVpns.length}>
              {@render vpnRows()}
            </PaneSection>
          {/if}
          {#if hosts.length}
            <PaneSection id="hosts" label={t("SSH_HOSTS")} count={hosts.length}>
              {@render hostRows()}
            </PaneSection>
          {/if}
          {#if keys.length}
            <PaneSection id="keys" label={t("SSH_KEYS")} count={keys.length}>
              {@render keyRows()}
            </PaneSection>
          {/if}
          {#if tunnelCount}
            <PaneSection id="tunnels" label={t("TUNNELS")} count={tunnelCount}>
              {@render tunnelRows()}
            </PaneSection>
          {/if}
          {#if ports.length}
            <PaneSection id="ports" label={t("PORTS")} count={ports.length} onOpen={() => connections.readPorts(profile)}>
              {@render portRows()}
            </PaneSection>
          {/if}
        </div>
      </ScrollCard>
    {/if}
  </div>
  {/if}
</div>

{#if snapshot && addingHost}
  <HostDialog initial={null} preset={hostPreset} {snapshot} {gate} onDismiss={() => (addingHost = false)} />
{/if}

{#if snapshot && editingHost}
  <HostDialog initial={editingHost} {snapshot} {gate} onDismiss={() => (editingHost = null)} />
{/if}

{#if deletingHost}
  {const host = $derived(deletingHost)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_SSH_HOST_CONFIRM", host.name)}
    confirmLabel={t("DELETE")}
    danger
    {gate}
    onConfirm={() => {
      const { id } = host;
      deletingHost = null;
      void run((key) => api.removeHost(id, key));
    }}
    onDismiss={() => (deletingHost = null)}
  />
{/if}

{#if editingVpn}
  <VpnDialog initial={editingVpn === "new" ? null : editingVpn} {gate} onDismiss={() => (editingVpn = null)} />
{/if}

{#if creatingKey}
  <KeyCreateDialog {gate} onDismiss={() => (creatingKey = false)} />
{/if}
{#if importingKey}
  <KeyImportDialog {gate} onDismiss={() => (importingKey = false)} />
{/if}

{#if openingPort}
  <PortDialog onDismiss={() => (openingPort = false)} />
{/if}

{#if snapshot && openingTunnel}
  <PublicTunnelDialog initial={openingTunnel.port} tool={snapshot.tunnelTools} {gate} onDismiss={() => (openingTunnel = null)} />
{/if}

{#if stoppingPort}
  {const target = $derived(stoppingPort)}
  <ConfirmDialog
    title={t("STOP")}
    text={t("STOP_PROCESS_CONFIRM", target.name)}
    confirmLabel={t("STOP")}
    danger
    {gate}
    onConfirm={() => {
      const { port } = target;
      stoppingPort = null;
      void run((key) => api.stopPort(port, key));
    }}
    onDismiss={() => (stoppingPort = null)}
  />
{/if}

{#if trusting}
  <HostKeyDialog question={trusting} onAnswered={() => (trusting = null)} />
{/if}

{#if deletingVpn}
  {const vpn = $derived(deletingVpn)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_VPN_CONFIRM", vpn.name)}
    confirmLabel={t("DELETE")}
    danger
    {gate}
    onConfirm={() => {
      const { id } = vpn;
      deletingVpn = null;
      void run((key) => api.removeVpn(id, key));
    }}
    onDismiss={() => (deletingVpn = null)}
  />
{/if}

{#if deletingKey}
  {const key = $derived(deletingKey)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_SSH_KEY_CONFIRM", key.name)}
    confirmLabel={t("DELETE")}
    danger
    {gate}
    onConfirm={() => {
      const { id } = key;
      deletingKey = null;
      void run((secret) => api.removeKey(id, secret));
    }}
    onDismiss={() => (deletingKey = null)}
  />
{/if}

{#if addingEnvironment}
  <EnvironmentDialog
    profile={addingEnvironment}
    isNew
    isActive={false}
    onSave={(saved) => ((addingEnvironment = null), backend.keep(saved))}
    onDismiss={() => (addingEnvironment = null)}
  />
{/if}

{#if gate.asking}
  <SecurityKeyDialog rejected={gate.rejected} onConfirm={(key) => gate.confirm(key)} onDismiss={() => gate.dismiss()} />
{/if}

{#if unlocking}
  <SecurityKeyDialog
    title={t("CONNECTIONS_LOCKED")}
    {rejected}
    onConfirm={(key) => void unlock(key)}
    onDismiss={() => {
      unlocking = false;
      rejected = false;
    }}
  />
{/if}
