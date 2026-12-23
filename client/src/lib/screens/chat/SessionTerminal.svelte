<script lang="ts">
  import History from "@lucide/svelte/icons/history";
  import Keyboard from "@lucide/svelte/icons/keyboard";
  import Power from "@lucide/svelte/icons/power";
  import SquareTerminal from "@lucide/svelte/icons/square-terminal";
  import type { Snippet } from "svelte";
  import { untrack } from "svelte";
  import { navigation } from "$lib/app/navigation.svelte";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { chatTerminals, RETRIED } from "$lib/data/chatTerminals.svelte";
  import { KeyGate } from "$lib/data/keyGate.svelte";
  import { joined } from "$lib/data/format";
  import { closingLosesWork, isBusyActivity, isIdleResident, PERSISTENT_ACTIVITY as PERSISTENT, sessionIdPreview } from "$lib/data/models";
  import { NO_LINK, type TerminalConnector } from "$lib/data/terminalLink";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { onSharedContent } from "$lib/platform/pastedContent";
  import TerminalSurface from "$lib/screens/terminal/TerminalSurface.svelte";
  import { TERMINAL_KEYS } from "$lib/screens/terminal/terminalKeys";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import { LINK_LOOKS } from "$lib/ui/linkStatus";
  import SecurityKeyDialog from "$lib/ui/SecurityKeyDialog.svelte";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import SoftKeys from "$lib/ui/SoftKeys.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import { SURFACE_FRAME_CLASS, SURFACE_KEYS_CLASS } from "$lib/ui/surfaceFrame";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { agentTabs } from "$lib/screens/agents/agentTabs.svelte";
  import { activityLook, type StatusLook } from "./activityLook";
  import { WorkClock } from "./workClock.svelte";
  import ChatTopActions from "./ChatTopActions.svelte";
  import CloseResidentDialog from "./CloseResidentDialog.svelte";
  import { panes } from "./panes.svelte";
  import { paneRole } from "./paneSurface";
  import type { ChatState } from "./state.svelte";

  interface Layer {
    id: string;
    chat: ChatState;
  }

  interface Props {
    tab: { id: string; title: string | null };
    chat: ChatState;
    layers: Layer[];
    focused: boolean;
    primary?: boolean;
    navigationIcon?: Snippet;
  }

  const { tab, chat, layers, focused, primary = false, navigationIcon }: Props = $props();

  const TAB_SHORTCUTS = ["tab.next", "tab.previous", "tab.pick"];

  const gate = new KeyGate();
  const surfaces = $state<Record<string, ReturnType<typeof TerminalSurface> | null>>({});
  let closing = $state(false);

  const held = $derived(chatTerminals.of(tab.id));
  const problem = $derived(chatTerminals.problemOf(tab.id, chat.sessionId));
  const shown = $derived(surfaces[tab.id] ?? null);
  const pane = paneRole() ?? "center";
  const listed = $derived(chat.listedEntry);
  const inApp = $derived(!held && !!listed && !listed.terminal && (listed.resident || isBusyActivity(listed.activity)));
  const activity = $derived(held ? (listed?.activity ?? null) : inApp ? (listed?.activity ?? PERSISTENT) : null);
  const sessionCopy = $derived(
    chat.sessionId ? { label: sessionIdPreview(chat.sessionId), value: chat.sessionId } : null,
  );
  const workingSince = $derived(listed?.activitySince ?? null);
  const clock = new WorkClock(() => workingSince);
  const timed = (look: StatusLook): StatusLook => (look.spinner ? { ...look, text: joined(look.text, clock.workedFor(workingSince)) } : look);

  const status = $derived.by((): StatusLook => {
    const named = sessionCopy?.label ?? t("NEW_CHAT");
    if (inApp) {
      const look = activityLook(activity, named);
      return timed({ ...look, text: joined(look.text, t("CHAT_OPEN_INTERFACE")) });
    }
    if (problem && problem !== "offline" && problem !== "busy") return { dot: "bg-red", spinner: false, text: named };
    if (!held) {
      const look = problem === "offline" ? LINK_LOOKS.disconnected : LINK_LOOKS.connecting;
      return { dot: look.dot, spinner: look.spinner, text: t(look.text) };
    }
    return timed(activityLook(activity, named));
  });

  const opener: TerminalConnector = (_hooks, cols, rows) => {
    void chatTerminals.open(tab.id, chat, tab.title, gate, cols, rows);
    return NO_LINK;
  };

  $effect(() => {
    const session = chat.sessionId;
    const agent = chat.agent;
    if (held && !chatTerminals.serves(tab.id, session, agent)) untrack(() => chatTerminals.detach(tab.id));
  });

  $effect(() => {
    for (const { id, chat: owner } of layers) {
      const kept = chatTerminals.of(id);
      const session = kept?.info.session;
      if (!kept || !session || session === owner.sessionId || kept.requested !== owner.sessionId || kept.agent !== owner.agent) continue;
      if (owner.agent) {
        untrack(() => {
          chatTerminals.adopt(id);
          owner.openAgentSession(session, owner.cwd);
        });
        continue;
      }
      const listed = chatListFor(owner.environment)?.sessions.find((entry) => entry.sessionId === session);
      if (!listed) continue;
      untrack(() => {
        chatTerminals.adopt(id);
        owner.openSession(listed);
      });
    }
  });

  $effect(() => {
    if (chatTerminals.reconnected(tab.id, chat.environment)) untrack(() => chatTerminals.retry(tab.id));
  });
  $effect(() => {
    if (chatTerminals.freed(tab.id, listed?.activity ?? null)) untrack(() => chatTerminals.retry(tab.id));
  });
  $effect(() => {
    if (chatTerminals.outdated(tab.id, listed?.activity ?? null)) untrack(() => chatTerminals.restart(tab.id));
  });
  $effect(() => {
    const shownTab = tab.id;
    untrack(() => {
      if (chatTerminals.problemOf(shownTab, chat.sessionId) === "failed") chatTerminals.retry(shownTab);
    });
  });
  $effect(() => {
    if (shown && !layout.touch) untrack(() => shown.focus());
  });
  $effect(() => {
    const surface = shown;
    if (!focused || !navigation.chatActive || !surface?.receives()) return;
    return onSharedContent((content) => {
      surface.receive(content);
      return true;
    });
  });

  const close = () => (held ? void chatTerminals.end(tab.id) : chat.closeResident());

  const startOver = () => {
    chatTerminals.detach(tab.id);
    chatTerminals.retry(tab.id);
    if (chat.agent) agentTabs.restart(chat);
    else chat.newSession();
  };
</script>

{#snippet retryAction()}
  <ActionButton
    text={t(problem === "locked" ? "UNLOCK" : problem === "busy" ? "OPEN_HERE" : "RESTART")}
    onclick={() => chatTerminals.retry(tab.id, true)}
  />
{/snippet}

<AppTopBar title={chat.agent ? chat.agentName : t("APP_NAME")} subtitle={status.text} subtitleCopy={sessionCopy} {navigationIcon}>
  {#snippet subtitleLeading()}
    <span class="flex" title={status.ring ? t("PERSISTENT_ALIVE") : undefined}>
      <StatusDot class={status.dot} loading={status.spinner} spinnerClass={status.tone} ring={status.ring} />
    </span>
  {/snippet}
  {#snippet actions()}
    {#if isIdleResident(activity)}
      <TooltipIconButton
        label={t("PERSISTENT_CLOSE")}
        onclick={() => (closingLosesWork(activity, listed?.kept ?? false) ? (closing = true) : close())}
      >
        <Power />
      </TooltipIconButton>
    {/if}
    {#if !panes.historyInList(pane)}
      <TooltipIconButton label={t("CHATS")} onclick={() => (panes.history[pane] = true)}>
        <History />
      </TooltipIconButton>
    {/if}
    <ChatTopActions agent={!!chat.agent} {primary} {pane} onNew={startOver} />
  {/snippet}
</AppTopBar>

<div class="relative min-h-0 flex-1 {SURFACE_FRAME_CLASS} bg-terminal">
  {#each layers as item (item.id)}
    {@const kept = chatTerminals.of(item.id)}
    {#if kept}
      <div class="absolute inset-0 {item.id === tab.id ? '' : 'pointer-events-none invisible'}">
        <TerminalSurface
          bind:this={surfaces[item.id]}
          connect={kept.connect}
          autofocus={false}
          appShortcuts={TAB_SHORTCUTS}
          pty={kept.info.pty}
          upload={kept.upload}
          server={kept.profile}
          onStatus={(status) => chatTerminals.report(item.id, status)}
        />
      </div>
    {/if}
  {/each}
  {#if !held && !problem}
    <div class="invisible absolute inset-0">
      {#key `${tab.id}:${chat.sessionId}`}
        <TerminalSurface connect={opener} autofocus={false} />
      {/key}
    </div>
  {/if}
  {#if !held && problem === "offline"}
    <ServerUnavailable class="absolute inset-0" />
  {:else if !held}
    <EmptyState
      loading={!problem}
      icon={SquareTerminal}
      text={problem === "locked"
        ? t("TERMINAL_LOCKED")
        : problem === "ended"
          ? t("CHAT_TERMINAL_ENDED", chat.agent ? chat.agentName : t("CLAUDE_CODE"))
          : problem === "busy"
            ? t("CHAT_TERMINAL_BUSY", chat.agent ? chat.agentName : t("CLAUDE_CODE"))
            : t("CHAT_TERMINAL_FAILED")}
      action={problem && !RETRIED.includes(problem) ? retryAction : undefined}
      class="absolute inset-0"
    />
  {/if}
</div>

{#if layout.touch && held}
  <div class={SURFACE_KEYS_CLASS}>
    <SoftKeys keys={TERMINAL_KEYS} onKey={(bytes) => shown?.sendKey(bytes)} />
    <TooltipIconButton label={t("KEYBOARD")} tooltip={false} class="size-8" onclick={() => shown?.toggleKeyboard()}>
      <Keyboard />
    </TooltipIconButton>
  </div>
{/if}

{#if closing}
  <CloseResidentDialog onConfirm={close} onDismiss={() => (closing = false)} />
{/if}

{#if gate.asking}
  <SecurityKeyDialog
    title={t("TERMINAL_LOCKED")}
    rejected={gate.rejected}
    onConfirm={(key) => gate.confirm(key)}
    onDismiss={() => gate.dismiss()}
  />
{/if}
