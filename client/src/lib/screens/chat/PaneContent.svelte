<script lang="ts">
  import type { Snippet } from "svelte";
  import { closeFilePreview, expandFilePreview, showGalleryItem } from "$lib/app/filePreview";
  import { navigation } from "$lib/app/navigation.svelte";
  import { claudeRefresh } from "$lib/data/claudeRefresh.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import PullToRefresh from "$lib/ui/PullToRefresh.svelte";
  import ClaudeActions from "$lib/screens/claude/ClaudeActions.svelte";
  import ClaudeDetail, { CLAUDE_MEMORY } from "$lib/screens/claude/ClaudeDetail.svelte";
  import ClaudeSections from "$lib/screens/claude/ClaudeSections.svelte";
  import BrowserView from "$lib/screens/browser/BrowserView.svelte";
  import AgentsView from "$lib/screens/agents/AgentsView.svelte";
  import DatabasesView from "$lib/screens/databases/DatabasesView.svelte";
  import ConnectionsView from "$lib/screens/connections/ConnectionsView.svelte";
  import HostTerminal from "$lib/screens/connections/HostTerminal.svelte";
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
  import FilePreview from "$lib/screens/shared/FilePreview.svelte";
  import SharedScreen from "$lib/screens/shared/SharedScreen.svelte";
  import ChatChats from "./ChatChats.svelte";
  import ChatTerminal from "./ChatTerminal.svelte";
  import ChatView from "./ChatView.svelte";
  import PaneHeader from "./PaneHeader.svelte";
  import PanelPreview, { previewFills } from "./PanelPreview.svelte";
  import PaneSurface from "./PaneSurface.svelte";
  import PaneTools from "./PaneTools.svelte";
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
    centerView: boolean;
    terminalCwd: string[];
    onPaneDrag?: PaneDrag;
    onTabDrag?: (id: string, pointerX: number) => boolean;
    onAgentTabDrag?: (id: string, pointerX: number) => boolean;
    lead?: Snippet;
  }

  const { role = "right", instant, centerView, terminalCwd, onPaneDrag, onTabDrag, onAgentTabDrag, lead }: Props =
    $props();

  const view = $derived(panes.viewAt(role));
  const openNote = $derived(panes.noteId === null ? null : notes.find(panes.noteId));

  const closeNote = () => {
    if (panes.noteId) notes.discardEmpty(panes.noteId);
    panes.noteId = null;
  };

  const focused = $derived(panes.focused === role);
  const group = $derived(panes.groupAt(role));
  const shownTab = $derived(panes.tabAt(role));
  const chatShown = $derived(group !== null && !!shownTab);
  const history = $derived(chatShown && panes.historyShown(role));
  const oneRow = $derived(layout.mobile && (!chatShown || history));
  const filled = $derived(previewFills(role));

  providePaneTail(() => (oneRow ? paneTail : null));

  $effect(() => {
    if (!panes.shows("claude")) panes.claudeDetail = null;
  });

  $effect(() => {
    if (!panes.shows("monitor")) panes.monitorLogs = false;
  });

  $effect(() =>
    navigation.intercept(() => {
      if (!navigation.chatActive || !panes.shownAt(role) || view !== "monitor" || !panes.monitorLogs) return false;
      panes.monitorLogs = false;
      return true;
    }),
  );

  $effect(() =>
    navigation.intercept(() => {
      if (!navigation.chatActive || !panes.shownAt(role) || view !== "claude" || panes.claudeDetail === null) {
        return false;
      }
      panes.claudeDetail = null;
      return true;
    }),
  );

  $effect(() =>
    navigation.intercept(() => {
      if (!navigation.chatActive || !panes.shownAt(role) || view !== "notes" || panes.noteId === null) return false;
      closeNote();
      return true;
    }),
  );
</script>

{#if filled}
  <PanelPreview {role} />
{:else}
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
    <div class="relative flex min-h-0 flex-1 flex-col">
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
        <ProjectFilesScreen {instant} elsewhere={centerView} />
      {:else if view === "monitor"}
        {#if panes.monitorLogs}
          <PaneHeader title={t("SERVER_LOGS")} onBack={() => (panes.monitorLogs = false)} actions={restartAction} />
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
        <DatabasesView elsewhere={centerView} />
      {:else if view === "devices"}
        {#key backend.activeId}
          <DevicesView />
        {/key}
        <EnvironmentLayers openIn={(profile) => deviceViews.of(profile).log}>
          {#snippet children(device, profile)}
            <DeviceLogcat {device} {profile} onBack={() => deviceViews.show(profile, { log: null })} />
          {/snippet}
        </EnvironmentLayers>
      {:else if view === "connections"}
        {#key backend.activeId}
          <ConnectionsView />
        {/key}
        <EnvironmentLayers openIn={(profile) => connections.openedHostOf(profile)}>
          {#snippet children(host, profile)}
            {#key host.id}
              <HostTerminal {host} {profile} onBack={() => connections.open(profile, null)} />
            {/key}
          {/snippet}
        </EnvironmentLayers>
      {:else if view === "agents"}
        <AgentsView
          {focused}
          {lead}
          trailing={oneRow ? undefined : chatActions}
          {onPaneDrag}
          onTabDrag={onAgentTabDrag}
        />
      {:else if view === "claude"}
        {#if panes.claudeDetail}
          {#key backend.activeId}
            <ClaudeDetail kind={panes.claudeDetail} onClose={() => (panes.claudeDetail = null)} />
          {/key}
        {:else}
          <PaneHeader title={t("CLAUDE")} actions={claudeActions} />
          <PullToRefresh
            refreshing={claudeRefresh.refreshing}
            onRefresh={() => void claudeRefresh.run()}
            memory={CLAUDE_MEMORY}
          >
            <div class="px-(--page-inset) pb-(--page-inset)">
              <ClaudeSections
                tick={claudeRefresh.tick}
                onOpen={(kind) => (panes.claudeDetail = kind)}
                onAccountsChanged={() => void claudeRefresh.run()}
              />
            </div>
          </PullToRefresh>
        {/if}
      {:else}
        <TerminalView cwd={terminalCwd} />
      {/if}

      {#if panes.previewing && navigation.previewPane && navigation.preview && !centerView && panes.filesRole === role}
        {@const request = navigation.preview}
        <div class="absolute inset-0 z-20">
          <FilePreview
            embedded
            url={request.url}
            filename={request.name}
            forcedKind={request.kind}
            onDelete={request.onDelete}
            links={request.links}
            gallery={request.gallery}
            drawing={request.drawing}
            file={request.file}
            facts={request.facts}
            onPick={showGalleryItem}
            onClose={closeFilePreview}
            onExpand={expandFilePreview}
          />
        </div>
      {/if}
    </div>
  </PaneSurface>
{/if}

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
  <ClaudeActions />
{/snippet}
