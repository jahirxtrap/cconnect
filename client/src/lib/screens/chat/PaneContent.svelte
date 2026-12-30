<script lang="ts" module>
  import { Trails } from "$lib/app/trails.svelte";
  import type { ClaudeKind } from "$lib/screens/claude/ClaudeDetail.svelte";

  interface Inside {
    logs: boolean;
    detail: ClaudeKind | null;
    note: string | null;
  }

  const insides = new Trails<Inside>(
    (one, other) => one.logs === other.logs && one.detail === other.detail && one.note === other.note,
  );
</script>

<script lang="ts">
  import type { Snippet } from "svelte";
  import { navigation } from "$lib/app/navigation.svelte";
  import { viewer } from "$lib/app/viewer.svelte";
  import { claudeRefresh } from "$lib/data/claudeRefresh.svelte";
  import { followRefresh } from "$lib/data/refresh.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import PullToRefresh from "$lib/ui/PullToRefresh.svelte";
  import RefreshButton from "$lib/ui/RefreshButton.svelte";
  import ClaudeDetail, { CLAUDE_MEMORY } from "$lib/screens/claude/ClaudeDetail.svelte";
  import ClaudeSections from "$lib/screens/claude/ClaudeSections.svelte";
  import BrowserView from "$lib/screens/browser/BrowserView.svelte";
  import AgentsView from "$lib/screens/agents/AgentsView.svelte";
  import DatabasesView from "$lib/screens/databases/DatabasesView.svelte";
  import ConnectionsView from "$lib/screens/connections/ConnectionsView.svelte";
  import HostTerminal from "$lib/screens/connections/HostTerminal.svelte";
  import { hostViews } from "$lib/screens/connections/hostViews.svelte";
  import DeviceLogcat from "$lib/screens/devices/DeviceLogcat.svelte";
  import DevicesView from "$lib/screens/devices/DevicesView.svelte";
  import { deviceViews } from "$lib/screens/devices/deviceViews.svelte";
  import ModsView from "$lib/screens/mods/ModsView.svelte";
  import MonitorActions from "$lib/screens/monitor/MonitorActions.svelte";
  import MonitorContent from "$lib/screens/monitor/MonitorContent.svelte";
  import RestartServerAction from "$lib/screens/monitor/RestartServerAction.svelte";
  import ServerLogs from "$lib/screens/monitor/ServerLogs.svelte";
  import NotesActions from "$lib/screens/notes/NotesActions.svelte";
  import NotesEditor from "$lib/screens/notes/NotesEditor.svelte";
  import NotesList from "$lib/screens/notes/NotesList.svelte";
  import { noteLabel, notes } from "$lib/screens/notes/notes.svelte";
  import ProjectFilesScreen from "$lib/screens/project/ProjectFilesScreen.svelte";
  import SharedScreen from "$lib/screens/shared/SharedScreen.svelte";
  import ChatChats from "./ChatChats.svelte";
  import ChatTerminal from "./ChatTerminal.svelte";
  import ChatView from "./ChatView.svelte";
  import PaneHeader from "./PaneHeader.svelte";
  import PaneSurface from "./PaneSurface.svelte";
  import PaneTools from "./PaneTools.svelte";
  import PaneViewer from "./PaneViewer.svelte";
  import TabStrip from "./TabStrip.svelte";
  import TerminalView from "./TerminalView.svelte";
  import { can } from "$lib/platform/appWindow";
  import { layout } from "$lib/platform/layout.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { connections } from "$lib/services/connections.svelte";
  import EnvironmentLayers from "$lib/ui/EnvironmentLayers.svelte";
  import { BAR_DIVIDER_CLASS } from "$lib/ui/divider";
  import type { PaneDrag } from "./paneDrag";
  import { panes } from "./panes.svelte";
  import { providePaneTail } from "./paneSurface";
  import { tabs, type PaneRole } from "./tabs.svelte";

  interface Props {
    role?: PaneRole;
    instant: boolean;
    terminalCwd: string[];
    onPaneDrag?: PaneDrag;
    onTabDrag?: (id: string, pointerX: number) => boolean;
    onAgentTabDrag?: (id: string, pointerX: number) => boolean;
    lead?: Snippet;
  }

  const { role = "right", instant, terminalCwd, onPaneDrag, onTabDrag, onAgentTabDrag, lead }: Props = $props();

  const view = $derived(panes.viewAt(role));
  const openNote = $derived(panes.noteId === null ? null : notes.find(panes.noteId));

  const inside = (): Inside => ({ logs: panes.monitorLogs, detail: panes.claudeDetail, note: panes.noteId });

  const closeLogs = () => insides.leave(view, inside, () => (panes.monitorLogs = false));

  const closeDetail = () => insides.leave(view, inside, () => (panes.claudeDetail = null));

  const closeNote = () =>
    insides.leave(view, inside, () => {
      if (panes.noteId) notes.discardEmpty(panes.noteId);
      panes.noteId = null;
    });

  const focused = $derived(panes.focused === role && viewer.at(role) === null);
  const group = $derived(panes.groupAt(role));
  const shownTab = $derived(panes.tabAt(role));
  const chatShown = $derived(group !== null && !!shownTab);
  const history = $derived(chatShown && panes.historyShown(role));
  const oneRow = $derived(layout.mobile && (!chatShown || history));

  providePaneTail(() => (oneRow ? paneTail : null));
  followRefresh(claudeRefresh, () => view === "claude");

  $effect(() => {
    if (!panes.shows("claude")) panes.claudeDetail = null;
  });

  $effect(() => {
    if (!panes.shows("monitor")) panes.monitorLogs = false;
  });

  const ahead = () => {
    if (!navigation.chatActive || !focused) return null;
    if (view === "devices") return deviceViews.ahead(backend.active);
    if (view === "connections") return hostViews.ahead(backend.active);
    return insides.ahead(view, inside(), ({ logs, detail, note }) => {
      if (note && !notes.find(note)) return null;
      return () => {
        panes.monitorLogs = logs;
        panes.claudeDetail = detail;
        panes.noteId = note;
      };
    });
  };

  navigation.intercept(
    () => {
      if (!navigation.chatActive || !panes.shownAt(role)) return null;
      if (view === "monitor" && panes.monitorLogs) return closeLogs;
      if (view === "claude" && panes.claudeDetail !== null) return closeDetail;
      if (view === "notes" && panes.noteId !== null) return closeNote;
      return null;
    },
    { forward: ahead },
  );
</script>

<PaneSurface {role} plain={chatShown || view === "agents"}>
  {#if chatShown && shownTab && !history}
    <TabStrip
      items={group === "right" ? tabs.right : tabs.center}
      activeId={shownTab.id}
      onSelect={(id) => panes.pickChat(group === "right" ? "right" : "center", id)}
      onNew={() => panes.newTab()}
      newShortcut="tab.new"
      onClose={(id) => panes.close(id)}
      onMove={(id, index) => tabs.move(id, index)}
      onDrop={() => panes.dropTab()}
      {onPaneDrag}
      {onTabDrag}
      group="chat"
      {focused}
      trailing={chatActions}
    />
  {:else if !oneRow && view !== "agents" && can.split}
    <PaneTools {onPaneDrag} />
  {/if}
  {#if view === "agents"}
    <div class="relative flex min-h-0 flex-1 flex-col">
      <AgentsView
        {focused}
        {lead}
        trailing={oneRow ? undefined : chatActions}
        {onPaneDrag}
        onTabDrag={onAgentTabDrag}
      />
    </div>
  {:else}
    <PaneViewer {role}>{@render content()}</PaneViewer>
  {/if}
</PaneSurface>

{#snippet content()}
  {#if chatShown && shownTab}
    {#if tabs.inTerminal(shownTab)}
      <ChatTerminal tab={shownTab} {focused} />
    {:else}
      <ChatView chat={tabs.stateFor(shownTab)} title={shownTab.title} viewKey={shownTab.id} {focused} />
    {/if}
    {#if history}
      <ChatChats chat={tabs.stateFor(shownTab)} {focused} {role} />
    {/if}
  {:else if view === "notes"}
    <PaneHeader
      title={openNote ? noteLabel(openNote) : t("NOTES")}
      actions={notesActions}
      onBack={openNote ? closeNote : undefined}
    />
    {#if openNote}
      <NotesEditor note={openNote} />
    {:else}
      <NotesList onOpen={(id) => (panes.noteId = id)} />
    {/if}
  {:else if view === "shared"}
    <SharedScreen />
  {:else if view === "project"}
    <ProjectFilesScreen {instant} />
  {:else if view === "monitor"}
    {#if panes.monitorLogs}
      <PaneHeader title={t("SERVER_LOGS")} onBack={closeLogs} actions={restartAction} />
      <ServerLogs />
    {:else}
      <PaneHeader title={t("MONITOR")} actions={monitorActions} />
      <MonitorContent onLogs={() => (panes.monitorLogs = true)} />
    {/if}
  {:else if view === "browser"}
    <BrowserView {focused} />
  {:else if view === "mods"}
    <ModsView chat={panes.focusedChat} />
  {:else if view === "databases"}
    <DatabasesView />
  {:else if view === "devices"}
    {#key backend.activeId}
      <DevicesView />
    {/key}
    <EnvironmentLayers openIn={(profile) => deviceViews.of(profile).log}>
      {#snippet children(device, profile)}
        <DeviceLogcat {device} {profile} onBack={() => deviceViews.leave(profile)} />
      {/snippet}
    </EnvironmentLayers>
  {:else if view === "connections"}
    {#key backend.activeId}
      <ConnectionsView />
    {/key}
    <EnvironmentLayers openIn={(profile) => connections.openedHostOf(profile)}>
      {#snippet children(host, profile)}
        {#key host.id}
          <HostTerminal {host} {profile} onBack={() => hostViews.leave(profile)} />
        {/key}
      {/snippet}
    </EnvironmentLayers>
  {:else if view === "claude"}
    {#if panes.claudeDetail}
      {#key backend.activeId}
        <ClaudeDetail kind={panes.claudeDetail} onClose={closeDetail} />
      {/key}
    {:else}
      <PaneHeader title={t("CLAUDE")} actions={claudeActions} />
      <PullToRefresh
        refresh={claudeRefresh}
        memory={CLAUDE_MEMORY}
      >
        <div class="px-(--page-inset) pb-(--page-inset)">
          <ClaudeSections
            tick={claudeRefresh.tick}
            onOpen={(kind) => (panes.claudeDetail = kind)}
            onAccountsChanged={claudeRefresh.run}
          />
        </div>
      </PullToRefresh>
    {/if}
  {:else}
    <TerminalView cwd={terminalCwd} />
  {/if}
{/snippet}

{#snippet chatActions()}
  <PaneTools tools={false} />
{/snippet}
{#snippet paneTail()}
  <div class="flex shrink-0 items-center gap-1 pl-1">
    <span class={BAR_DIVIDER_CLASS}></span>
    <PaneTools tools={false} />
  </div>
{/snippet}

{#snippet notesActions()}
  <NotesActions
    note={openNote}
    onNew={() => {
      closeNote();
      panes.noteId = notes.create();
    }}
    onClosed={() => (panes.noteId = null)}
  />
{/snippet}

{#snippet monitorActions()}
  <MonitorActions />
{/snippet}

{#snippet restartAction()}
  <RestartServerAction />
{/snippet}

{#snippet claudeActions()}
  <RefreshButton refresh={claudeRefresh} />
{/snippet}
