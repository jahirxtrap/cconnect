<script lang="ts">
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import Keyboard from "@lucide/svelte/icons/keyboard";
  import Network from "@lucide/svelte/icons/network";
  import Search from "@lucide/svelte/icons/search";
  import Settings from "@lucide/svelte/icons/settings";
  import SquareTerminal from "@lucide/svelte/icons/square-terminal";
  import { tick } from "svelte";
  import { activeScope } from "$lib/app/activeScope.svelte";
  import { screenFor } from "$lib/app/screens";
  import { osIcon } from "$lib/design/osIcons";
  import { shellIcon } from "$lib/design/shellIcons";
  import { connectionFailureText, type ServerSshHost } from "$lib/data/connectionModels";
  import { keyRefused } from "$lib/data/keyGate.svelte";
  import { sshAddress } from "$lib/data/sshStore.svelte";
  import { paneFocus } from "$lib/data/paneFocus.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { securityKeys } from "$lib/data/securityKeys.svelte";
  import { terminalTabs, type TerminalTab } from "$lib/data/terminalTabs.svelte";
  import { useShortcut } from "$lib/platform/useShortcut.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import { listTerminals } from "$lib/services/terminalApi";
  import { uploadForTerminal } from "$lib/services/uploadApi";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import { SURFACE_FRAME_CLASS, SURFACE_KEYS_CLASS } from "$lib/ui/surfaceFrame";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MenuSub from "$lib/ui/MenuSub.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { TERMINAL_KEYS } from "$lib/screens/terminal/terminalKeys";
  import SoftKeys from "$lib/ui/SoftKeys.svelte";
  import TerminalSurface from "$lib/screens/terminal/TerminalSurface.svelte";
  import { floatNotice } from "$lib/ui/floatNotice.svelte";
  import SecurityKeyDialog from "$lib/ui/SecurityKeyDialog.svelte";
  import { panes as paneViews } from "./panes.svelte";
  import TabStrip from "./TabStrip.svelte";

  interface Props {
    cwd: string[];
  }

  const { cwd }: Props = $props();

  let menuOpen = $state(false);
  let unlocking = $state(false);
  let rejected = $state(false);
  let closing = $state<TerminalTab | null>(null);
  let trusting = $state<{ host: ServerSshHost; fingerprint: string; answer: (accepted: boolean) => void } | null>(
    null,
  );

  const focused = $derived(activeScope() === "terminal");
  const online = $derived(serverStatus.online);
  const hosts = $derived(connections.stateOf(backend.active)?.hosts ?? []);
  const RESERVED_KEYS = ["t", "w"];
  const panes: Record<string, ReturnType<typeof TerminalSurface> | null> = {};

  const focusActive = () => {
    const id = terminalTabs.activeId;
    if (id === null) return;
    void tick().then(() => panes[id]?.focus());
  };

  const select = (id: string) => {
    terminalTabs.select(id);
    focusActive();
  };

  const unlocked = $derived(securityKeys.unlocked(backend.active));

  const refresh = async (key = securityKeys.current) => {
    if (!online) return;
    const listed = await listTerminals(key);
    if (listed) terminalTabs.sync(listed);
  };

  const create = async () => {
    if (!online) return;
    if (!unlocked) {
      rejected = false;
      unlocking = true;
      return;
    }
    if (!(await terminalTabs.create(cwd))) {
      rejected = true;
      unlocking = true;
      return;
    }
    focusActive();
  };

  const answerTrust = (accepted: boolean) => {
    trusting?.answer(accepted);
    trusting = null;
  };

  const openHost = async (host: ServerSshHost) => {
    const opened = await terminalTabs.openHost(
      host,
      (fingerprint) => new Promise((answer) => (trusting = { host, fingerprint, answer })),
    );
    if (!opened) return;
    if (opened.ok) focusActive();
    else if (keyRefused(opened)) {
      rejected = true;
      unlocking = true;
    } else floatNotice.tell(connectionFailureText(opened.failure, host.host));
  };

  const openMenu = (open: boolean) => {
    menuOpen = open;
    if (!open || !online) return;
    void refresh();
    void connections.refresh(backend.active);
  };

  const unlock = async (key: string) => {
    if (!(await listTerminals(key))) {
      rejected = true;
      return;
    }
    securityKeys.set(key);
    unlocking = false;
    rejected = false;
  };

  const drop = async (tab: TerminalTab) => {
    await terminalTabs.drop(tab);
    await refresh();
    focusActive();
  };

  const closeTab = async (id: string) => {
    const tab = terminalTabs.items.find((item) => item.id === id);
    if (!tab) return;
    if (await terminalTabs.needsConfirm(tab)) closing = tab;
    else await drop(tab);
  };

  const confirmClose = (tab: TerminalTab) => {
    closing = null;
    void drop(tab);
  };

  useShortcut("terminal.tab.new", () => void create(), () => serverStatus.allows(true));
  useShortcut("terminal.tab.close", () => {
    if (terminalTabs.activeId !== null) closeTab(terminalTabs.activeId);
  });
  useShortcut("terminal.tab.next", () => terminalTabs.selectNext());
  useShortcut("terminal.tab.previous", () => terminalTabs.selectPrev());

  $effect(() => paneFocus.register("terminal", focusActive));

  $effect(() => {
    void refresh(securityKeys.current);
  });
</script>

{#snippet tabIcon(id: string)}
  {@const tab = terminalTabs.items.find((item) => item.id === id)}
  {@const Icon = tab ? (tab.local ? shellIcon(tab.shell) : osIcon(tab.os)) : null}
  {#if Icon}
    <Icon class="size-4 shrink-0" aria-hidden="true" />
  {:else}
    <SquareTerminal size={16} class="shrink-0" />
  {/if}
{/snippet}

{#snippet terminalActions()}
  <PopupMenu open={menuOpen} onOpenChange={openMenu} label={t("MORE_OPTIONS")}>
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    {#if terminalTabs.activeId !== null}
      <MenuItem
        icon={Search}
        text={t("SEARCH")}
        shortcut="terminal.find"
        onclick={() => panes[terminalTabs.activeId ?? ""]?.find()}
      />
    {/if}
    {#if hosts.length}
      <MenuSub icon={Network} text={t("SSH_HOSTS")} enabled={serverStatus.allows(true)}>
        {#each hosts as host (host.id)}
          {@const OsIcon = osIcon(host.os)}
          <MenuItem
            icon={OsIcon ? undefined : SquareTerminal}
            text={host.name || host.host}
            description={sshAddress(host)}
            needsServer
            onclick={() => void openHost(host)}
          >
            {#snippet leading()}
              {#if OsIcon}
                <OsIcon class="size-4 shrink-0" aria-hidden="true" />
              {/if}
            {/snippet}
          </MenuItem>
        {/each}
      </MenuSub>
    {/if}
    {#if paneViews.offers("connections")}
      <MenuItem
        icon={Settings}
        text={t("MANAGE_SSH_HOSTS")}
        onclick={() => {
          menuOpen = false;
          screenFor("connections").open();
        }}
      />
    {/if}
  </PopupMenu>
{/snippet}

{#snippet unlockAction()}
  <ActionButton
    text={t("UNLOCK")}
    onclick={() => {
      rejected = false;
      unlocking = true;
    }}
  />
{/snippet}

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  class="relative flex min-h-0 flex-1 flex-col"
  onpointerdowncapture={() => paneFocus.set("terminal")}
>
  <TabStrip
    items={terminalTabs.items.map((tab) => ({ id: tab.id, title: terminalTabs.titleOf(tab) }))}
    activeId={terminalTabs.activeId}
    onSelect={select}
    onNew={() => void create()}
    newNeedsServer
    onClose={(id) => void closeTab(id)}
    onMove={(id, index) => terminalTabs.move(id, index)}
    newLabel={t("NEW_TERMINAL")}
    newShortcut="terminal.tab.new"
    emptyTitle={t("TERMINAL")}
    dot={false}
    sub
    {focused}
    trailing={terminalActions}
    leading={tabIcon}
  />

  <div
    class="relative min-h-0 flex-1 {terminalTabs.items.length ? `${SURFACE_FRAME_CLASS} bg-terminal` : ''}"
  >
    {#each terminalTabs.items as tab (tab.id)}
      {@const connect = terminalTabs.connectorOf(tab.id)}
      {#if connect}
        <div class="absolute inset-0 {tab.id === terminalTabs.activeId ? '' : 'pointer-events-none invisible'}">
          <TerminalSurface
            bind:this={panes[tab.id]}
            {connect}
            autofocus={false}
            reserved={RESERVED_KEYS}
            pty={tab.pty}
            upload={tab.local ? (file) => uploadForTerminal(file, backend.find(tab.environment)) : null}
            server={tab.local ? backend.find(tab.environment) : null}
            onTitle={(title) => terminalTabs.report(tab.id, title)}
          />
        </div>
      {/if}
    {/each}

    {#if !terminalTabs.items.length && serverStatus.unavailable}
      <ServerUnavailable class="absolute inset-0" />
    {:else if !terminalTabs.items.length}
      <EmptyState
        loading={unlocked === null}
        icon={SquareTerminal}
        text={unlocked ? t("NO_TERMINALS") : t("TERMINAL_LOCKED")}
        action={unlocked === false ? unlockAction : undefined}
        class="absolute inset-0"
      />
    {/if}
  </div>

  {#if layout.touch && terminalTabs.activeId}
    <div class={SURFACE_KEYS_CLASS}>
      <SoftKeys keys={TERMINAL_KEYS} onKey={(bytes) => panes[terminalTabs.activeId ?? ""]?.sendKey(bytes)} />
      <TooltipIconButton
        label={t("KEYBOARD")}
        tooltip={false}
        class="size-8"
        onclick={() => panes[terminalTabs.activeId ?? ""]?.toggleKeyboard()}
      >
        <Keyboard />
      </TooltipIconButton>
    </div>
  {/if}
</div>

{#if unlocking}
  <SecurityKeyDialog
    title={t("TERMINAL_LOCKED")}
    {rejected}
    onConfirm={(key) => void unlock(key)}
    onDismiss={() => {
      unlocking = false;
      rejected = false;
    }}
  />
{/if}

{#if closing}
  {@const tab = closing}
  <ConfirmDialog
    title={t("CLOSE")}
    text={t("CLOSE_TERMINAL_CONFIRM", terminalTabs.titleOf(tab))}
    confirmLabel={t("CLOSE")}
    danger
    onConfirm={() => confirmClose(tab)}
    onDismiss={() => (closing = null)}
  />
{/if}

{#if trusting}
  <ConfirmDialog
    title={trusting.host.name || trusting.host.host}
    text={t("SSH_KEY_CHANGED", trusting.host.host, trusting.fingerprint)}
    confirmLabel={t("SSH_KEY_TRUST_CONFIRM")}
    danger
    onConfirm={() => answerTrust(true)}
    onDismiss={() => answerTrust(false)}
  />
{/if}
