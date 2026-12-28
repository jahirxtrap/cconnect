<script lang="ts">
  import { flushSync } from "svelte";
  import Menu from "@lucide/svelte/icons/menu";
  import { closeFilePreview } from "$lib/app/filePreview";
  import { navigation } from "$lib/app/navigation.svelte";
  import RouteScreen from "$lib/app/RouteScreen.svelte";
  import { appUpdate } from "$lib/data/appUpdate.svelte";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { theme } from "$lib/design/theme.svelte";
  import { serverStatus, type CompatNotice } from "$lib/data/serverStatus.svelte";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { isMobile, isTauri } from "$lib/platform";
  import { can } from "$lib/platform/appWindow";
  import { layout } from "$lib/platform/layout.svelte";
  import { useShortcut } from "$lib/platform/useShortcut.svelte";
  import { useAgents } from "$lib/services/agents.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { dockSpot } from "$lib/ui/dockArea.svelte";
  import Drawer from "$lib/ui/Drawer.svelte";
  import { DROP_BORDER_CLASS } from "$lib/ui/fileDrop";
  import NoticeCard from "$lib/ui/NoticeCard.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { resizeHandle } from "$lib/ui/resizeHandle";
  import { settling } from "$lib/ui/settling.svelte";
  import AgentList from "$lib/screens/agents/AgentList.svelte";
  import ChatChats from "./ChatChats.svelte";
  import ChatTerminal from "./ChatTerminal.svelte";
  import ChatView from "./ChatView.svelte";
  import CompanionRail from "./CompanionRail.svelte";
  import PaneActions from "./PaneActions.svelte";
  import { chatBackground } from "$lib/data/chatBackground.svelte";
  import { MOD_BACKGROUND } from "$lib/design/backgrounds";
  import ModBackdrop from "$lib/screens/mods/ModBackdrop.svelte";
  import { backdropOf, lookCssOf, veilOf, windowBackdrop } from "./backdrop.svelte";
  import ChatBackdrop from "./ChatBackdrop.svelte";
  import VeilBand from "./VeilBand.svelte";
  import { provideWindowVeil } from "./windowVeil";
  import { paneCardClass } from "./paneChrome";
  import PaneContent from "./PaneContent.svelte";
  import PanelPreview, { previewFills } from "./PanelPreview.svelte";
  import PaneViewMenu from "./PaneViewMenu.svelte";
  import ChatList from "./ChatList.svelte";
  import ChatListDialogs from "./ChatListDialogs.svelte";
  import { listControls } from "./listControls.svelte";
  import { panes } from "./panes.svelte";
  import LeftPane, { LEFT_MIN_WIDTH, RAIL_WIDTH } from "./LeftPane.svelte";
  import OrganizeDialog from "./OrganizeDialog.svelte";
  import TabStrip from "./TabStrip.svelte";
  import type { ChatState } from "./state.svelte";
  import { tabs, type PaneRole } from "./tabs.svelte";
  import { drawer } from "./drawer.svelte";

  useAgents();

  const listChat = $derived(panes.listChat);
  const paneLayer = $derived(layout.mobile && panes.overlaid);
  let paneOpened = $state(false);
  let layerFrame = $state<HTMLElement | null>(null);
  const paneKept = $derived(paneOpened && layout.mobile && panes.kind !== panes.centerKind);
  const centerGroup = $derived(panes.groupAt("center"));
  const shownTab = $derived(layout.mobile && !paneLayer ? panes.focusedTab : panes.tabAt("center"));

  const accentOf = (environmentId: string | null | undefined) => {
    const accent = backend.environments.find((item) => item.id === environmentId)?.accent ?? null;
    return theme.accentVars(accent === null ? theme.appAccent : theme.resolve(accent));
  };

  const centerAccent = $derived(
    accentOf(layout.mobile && centerGroup !== null ? shownTab?.environmentId : panes.environmentAt("center")),
  );
  const leftAccent = $derived(accentOf(panes.listEnvironment));
  const rightAccent = $derived(accentOf(panes.environmentAt("right")));

  const MIN_SIDE_WIDTH = 280;

  const NOTICE_KEYS: Record<CompatNotice, string> = {
    app_outdated: "COMPAT_APP_OUTDATED",
    server_outdated: "COMPAT_SERVER_OUTDATED",
    cli_outdated: "COMPAT_CLI_OUTDATED",
    unauthorized: "COMPAT_UNAUTHORIZED",
    token_rejected: "COMPAT_TOKEN_REJECTED",
    update_available: "UPDATE_AVAILABLE",
  };

  let expanded = $state(settings.leftExpanded);
  let leftWidth = $derived(settings.leftWidth);
  let rightWidth = $derived(settings.rightWidth);
  let resizing = $state(false);
  let pinned: { left: number; right: number } | null = null;

  const sideRoom = $derived(layout.width - MIN_SIDE_WIDTH);

  const fitWidths = (left: number, leftMin: number, right: number, rightMin: number) => {
    const excess = left + right - sideRoom;
    const slack = left - leftMin + right - rightMin;
    if (excess <= 0 || slack <= 0) return { left, right };
    const share = Math.min(excess, slack) / slack;
    return { left: left - (left - leftMin) * share, right: right - (right - rightMin) * share };
  };

  const leftMin = $derived(expanded ? LEFT_MIN_WIDTH : RAIL_WIDTH);
  const leftWanted = $derived(expanded ? Math.max(leftWidth, LEFT_MIN_WIDTH) : RAIL_WIDTH);
  const sides = $derived(fitWidths(leftWanted, leftMin, Math.max(rightWidth, MIN_SIDE_WIDTH), MIN_SIDE_WIDTH));
  const panelWidth = $derived(Math.round(sides.right));
  const rightShown = $derived(panes.open && !navigation.centered);
  const leftShown = $derived(Math.round(rightShown ? sides.left : fitWidths(leftWanted, leftMin, 0, 0).left));

  const pushed = (value: number, kept: number, min: number) => Math.max(min, Math.min(kept, sideRoom - value));

  const pinWidths = (active: boolean) => {
    resizing = active;
    if (active) {
      pinned = { left: leftShown, right: panelWidth };
      if (expanded) leftWidth = leftShown;
      rightWidth = panelWidth;
      return;
    }
    pinned = null;
    if (expanded) settings.leftWidth = leftWidth;
    settings.rightWidth = rightWidth;
  };

  const centerView = $derived(panes.centerView && !layout.mobile);
  const centerFilled = $derived(previewFills("center"));
  const centerFocused = $derived(layout.mobile ? !paneLayer : panes.focused === "center");
  const chatFocused = $derived(centerFocused && !panes.centerBusy);

  const terminalCwd = $derived([panes.contextChat.workingPath, panes.contextChat.defaultCwd].filter(Boolean));

  let dismissed = $state<CompatNotice[]>([]);
  let composerHeight = $state(0);
  let paneFrame = $state<HTMLElement | null>(null);

  const framed = $derived(!layout.mobile && can.frame);

  const withDrawer = $derived(layout.mobile || can.drawer);

  const paneGap = $derived.by(() => {
    void layout.width;
    return paneFrame ? parseFloat(getComputedStyle(paneFrame).paddingLeft) : 0;
  });

  $effect(() => {
    if (paneLayer) paneOpened = true;
  });

  $effect(() => {
    dockSpot.within = paneLayer ? layerFrame : null;
    return () => (dockSpot.within = null);
  });

  $effect(() =>
    navigation.intercept(() => {
      if (!navigation.chatActive || !paneLayer) return false;
      panes.setOpen(false);
      return true;
    }),
  );

  $effect(() => {
    navigation.routeLocked =
      navigation.chatActive && !layout.mobile && panes.open && panes.focused === "right";
  });

  const updatesHere = (notice: CompatNotice) =>
    !isMobile && (notice === "update_available" || (notice === "app_outdated" && isTauri && appUpdate.available));

  const NOTICE_SETTINGS: Partial<Record<CompatNotice, string>> = {
    unauthorized: "environments",
    token_rejected: "environments",
    server_outdated: "server",
    cli_outdated: "cli",
  };

  const noticeAction = (notice: CompatNotice): (() => void) | null => {
    if (updatesHere(notice)) return appUpdate.here ? () => !appUpdate.downloading && appUpdate.act() : null;
    if (notice === "cli_outdated" && layout.mobile) {
      return navigation.reaches("/claude") ? () => navigation.openClaude("cli") : null;
    }
    return navigation.reaches("/settings") ? () => navigation.openSettings(NOTICE_SETTINGS[notice] ?? "about") : null;
  };

  const notices = $derived(
    serverStatus.notices.filter((notice) => !dismissed.includes(notice) && noticeAction(notice) !== null),
  );

  const dismissNotice = (notice: CompatNotice) => {
    if (notice === "update_available") serverStatus.skipRelease();
    else dismissed = [...dismissed, notice];
  };

  const tabShift = settling(() => tabs.activeId);
  const routeShift = settling(() => navigation.centered);
  const modeShift = settling(() => layout.mobile);
  const sizeShift = settling(() => layout.width);
  const instantLayout = $derived(tabShift.active);
  const still = $derived(resizing || routeShift.active || modeShift.active || sizeShift.active);

  let frame = $state<HTMLDivElement | null>(null);
  let frameWidth = $state(0);
  let centerWidth = $state(0);
  let frameHeight = $state(0);
  let gapPx = $state(0);
  let cornerPx = $state(0);

  const lengthOf = (host: HTMLElement, token: string) => {
    const probe = document.createElement("div");
    probe.style.position = "absolute";
    probe.style.visibility = "hidden";
    probe.style.width = `var(${token})`;
    host.appendChild(probe);
    const width = probe.getBoundingClientRect().width;
    probe.remove();
    return width;
  };

  $effect(() => {
    if (!frame) return;
    gapPx = lengthOf(frame, "--pane-gap");
    cornerPx = lengthOf(frame, "--radius-panel");
  });

  const roundedHole = (left: number, right: number, top: number, bottom: number) => {
    const r = Math.min(cornerPx, (right - left) / 2, (bottom - top) / 2);
    const arc = `A${r} ${r} 0 0 1`;
    return (
      `M${left + r} ${top}H${right - r}${arc} ${right} ${top + r}V${bottom - r}${arc} ${right - r} ${bottom}` +
      `H${left + r}${arc} ${left} ${bottom - r}V${top + r}${arc} ${left + r} ${top}Z`
    );
  };

  const holePath = $derived.by(() => {
    const above = layout.safeTop;
    const top = above + gapPx;
    const bottom = above + frameHeight - gapPx;
    const centerRight = frameWidth - (rightShown ? panelWidth + 2 * gapPx : gapPx);
    const rightEnd = frameWidth - gapPx;
    return [
      `M0 0H${frameWidth}V${above + frameHeight}H0Z`,
      roundedHole(leftShown, centerChat ? centerRight : leftShown, top, bottom),
      roundedHole(rightChat ? rightEnd - panelWidth : rightEnd, rightEnd, top, bottom),
    ].join("");
  });

  $effect(() => {
    layout.bottomInset = (paneLayer || panes.centerBusy || centerGroup === null ? 0 : composerHeight) + paneGap;
    return () => (layout.bottomInset = 0);
  });

  $effect(() => {
    const desktop = framed && (navigation.chatActive || navigation.centered);
    layout.leftInset = desktop ? (expanded ? leftShown : RAIL_WIDTH) : 0;
    layout.rightInset = desktop ? (rightShown ? panelWidth + 2 * paneGap : paneGap) : 0;
    layout.insetsAnimated = !still;
    return () => {
      layout.leftInset = 0;
      layout.rightInset = 0;
      layout.insetsAnimated = false;
    };
  });

  const focusFrom = (event: PointerEvent, role: PaneRole) => {
    if (layout.mobile || navigation.centered) return;
    if ((event.target as HTMLElement | null)?.closest('[role="separator"]')) return;
    flushSync(() => panes.focus(role));
  };

  const chatsSide = $derived(panes.open && centerGroup !== null && panes.groupAt("right") !== null);
  const centerChat = $derived<ChatState | null>(
    navigation.centered || centerFilled
      ? null
      : centerGroup !== null
        ? shownTab
          ? tabs.stateFor(shownTab)
          : null
        : panes.chatAt("center"),
  );
  const rightChat = $derived(rightShown && !layout.mobile && !previewFills("right") ? panes.chatAt("right") : null);
  const paneShift = settling(() => rightShown);
  const holeShift = settling(() => `${centerChat !== null}|${rightChat !== null}`);
  const holeInstant = $derived(holeShift.active && !paneShift.active);
  const layerChat = $derived(paneLayer && !previewFills("right") ? panes.chatAt("right") : null);
  const paneChats = $derived(
    paneLayer
      ? [layerChat]
      : !layout.mobile && panes.focused === "right"
        ? [rightChat, centerChat]
        : [centerChat, rightChat],
  );
  const modBackground = $derived(chatBackground.current === MOD_BACKGROUND);
  const draws = (chat: ChatState | null): chat is ChatState =>
    chat !== null && backdropOf(chat.mods.look, modBackground, chatBackground.current);
  const owner = $derived(paneChats.find((chat) => draws(chat) && !!chat.mods.look) ?? paneChats.find(draws) ?? null);
  const backdropShown = $derived(owner !== null);
  const layerArt = $derived(paneLayer && backdropShown);
  const veil = $derived(owner ? veilOf(owner.mods.look, modBackground) : null);
  const paletteChat = $derived(owner ?? paneChats.find((chat) => chat !== null) ?? null);
  const lookCss = $derived(lookCssOf(paletteChat?.mods.look ?? null, modBackground, backdropShown));

  $effect(() => {
    windowBackdrop.shown = backdropShown;
    windowBackdrop.owner = owner;
    windowBackdrop.lookCss = lookCss;
  });

  provideWindowVeil({
    veil: () => veil,
    column: () => !settings.chatFullWidth,
    still: stillArt,
  });

  $effect(() =>
    navigation.intercept(() => {
      if (!navigation.chatActive || !panes.previewing) return false;
      closeFilePreview();
      return true;
    }),
  );

  const paneAt = (pointerX: number): PaneRole =>
    pointerX >= layout.width - panelWidth ? "right" : "center";

  const dragPanes = (pointerX: number, done: boolean, origin: PaneRole) => {
    const target = paneAt(pointerX);
    const reached = target !== origin;

    if (!done) {
      panes.dropTarget = reached ? target : null;
      return;
    }

    panes.dropTarget = null;
    if (!reached) return;
    panes.swap();
    panes.commit();
  };

  const dragTab = (id: string, pointerX: number) => panes.dragTab(id, paneAt(pointerX));

  const dragAgentTab = (id: string, pointerX: number) => panes.dragAgentTab(id, paneAt(pointerX));

  const dockLift = $derived(
    Math.max(0, layout.dockInset - composerHeight - layout.safeBottom - layout.keyboard - paneGap),
  );

  $effect(() => {
    const environmentIds = [...new Set(tabs.list.map((tab) => tab.environmentId))];
    for (const id of environmentIds) {
      const sessions = chatListFor(backend.find(id))?.sessions;
      if (sessions?.length) tabs.applyLiveSessions(id, sessions);
    }
  });

  const setExpanded = (value: boolean) => {
    expanded = value;
    settings.leftExpanded = value;
  };

  const drawerAllowed = $derived(withDrawer && panes.listCentered);

  useShortcut("panel.left", () => {
    if (withDrawer) drawer.open = drawerAllowed && !drawer.open;
    else setExpanded(!expanded);
  });

  useShortcut("panel.right", () => panes.setOpen(!panes.open));

  useShortcut("panel.view", () => {
    if (layout.mobile) return false;
    panes.showCenterView(!panes.centerView);
  });

  $effect(() => {
    if (!drawerAllowed) drawer.open = false;
  });

  $effect(() => panes.adoptLayout(layout.mobile));

  $effect(() =>
    navigation.intercept(() => {
      if (!drawer.showing) return false;
      drawer.open = false;
      return true;
    }),
  );
</script>

{#if paneKept}
  <div
    bind:this={layerFrame}
    class="safe-area fixed inset-x-0 top-0 z-40 bg-background {paneLayer ? '' : 'invisible'}"
    style="height: calc(100% - var(--keyboard, 0px)); {rightAccent}; {layerArt ? lookCss : ''}"
    inert={!paneLayer}
  >
    <div data-art-host data-veil-card class="relative h-full {layerArt ? 'over-backdrop' : ''}">
      {#if layerArt && owner}
        {@render windowArt(owner)}
        {@render chatBand()}
      {/if}
      <PaneContent instant={instantLayout} centerView={false} {terminalCwd} />
    </div>
  </div>
{/if}

<div
  bind:this={frame}
  data-art-host
  bind:clientWidth={frameWidth}
  bind:clientHeight={frameHeight}
  class="relative isolate flex h-full {backdropShown ? 'over-backdrop' : framed ? 'bg-surface' : ''}"
  style={lookCss || undefined}
>
  {#if owner && !layerArt}
    {@render windowArt(owner)}
    {#if framed}
      <svg aria-hidden="true" class="behind-status-bar behind-keyboard pointer-events-none absolute inset-0 -z-10 w-full">
        <path class="gutter-veil {still || holeInstant ? 'gutter-veil-still' : ''}" fill-rule="evenodd" style="d: path('{holePath}')" />
      </svg>
    {/if}
  {/if}
  {#if framed}
    <LeftPane
      accent={leftAccent}
      glass={backdropShown}
      {expanded}
      width={leftShown}
      max={sideRoom - (rightShown ? MIN_SIDE_WIDTH : 0)}
      resizing={still}
      onExpanded={setExpanded}
      onWidth={(value) => {
        leftWidth = value;
        if (panes.open && pinned) rightWidth = pushed(value, pinned.right, MIN_SIDE_WIDTH);
      }}
      onDragging={pinWidths}
      onNewChat={() => {
        panes.newListChat();
        navigation.showChat();
      }}
    >
      {@render sideList(false, () => setExpanded(false), () => navigation.showChat())}
    </LeftPane>
  {/if}

  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    data-veil-card
    bind:clientWidth={centerWidth}
    class="relative flex min-w-0 flex-1 flex-col {framed
      ? `my-(--pane-gap) ${paneCardClass(backdropShown, centerChat !== null)}`
      : ''}"
    style={centerAccent}
    data-unfocused={centerFocused || navigation.centered ? undefined : true}
    onpointerdowncapture={(event) => focusFrom(event, "center")}
  >
    {#if centerChat}
      {@render chatBand()}
    {/if}
    {#if navigation.centered}
      <div class="flex min-h-0 flex-1 flex-col">
        <RouteScreen />
      </div>
    {/if}
    <div class={navigation.centered ? "hidden" : "contents"} inert={navigation.centered}>
      {#if centerFilled}
        <PanelPreview role="center" />
      {:else if centerGroup === null}
        <PaneContent
          role="center"
          instant={instantLayout}
          {centerView}
          {terminalCwd}
          onPaneDrag={panes.open ? (dx, done) => dragPanes(dx, done, "center") : undefined}
          onAgentTabDrag={dragAgentTab}
          lead={withDrawer ? menuButton : undefined}
        />
      {:else}
        {#if !layout.mobile}
          <TabStrip
            items={tabs.center}
            activeId={tabs.activeId}
            onSelect={(id) => panes.pickChat("center", id)}
            onNew={() => panes.newTab()}
            newShortcut="tab.new"
            onClose={(id) => panes.close(id)}
            onMove={(id, index) => tabs.move(id, index)}
            onDrop={() => panes.dropTab()}
            onPaneDrag={panes.open ? (dx, done) => dragPanes(dx, done, "center") : undefined}
            onTabDrag={chatsSide ? dragTab : undefined}
            group="chat"
            focused={chatFocused}
            sub={can.rail}
            trailing={can.rail ? undefined : centerActions}
          />
        {/if}
        {#if shownTab && tabs.inTerminal(shownTab)}
          <ChatTerminal tab={shownTab} focused={chatFocused} primary navigationIcon={withDrawer ? menuButton : undefined} />
        {:else if shownTab}
          <ChatView
            chat={tabs.stateFor(shownTab)}
            title={shownTab.title}
            viewKey={shownTab.id}
            primary
            focused={chatFocused}
            {dockLift}
            instant={instantLayout}
            navigationIcon={withDrawer ? menuButton : undefined}
            notices={notices.length ? compatNotices : undefined}
            onComposerHeight={(height) => (composerHeight = height)}
          />
        {/if}
        {#if shownTab && panes.historyShown("center")}
          <ChatChats chat={tabs.stateFor(shownTab)} focused={chatFocused} role="center" />
        {/if}
      {/if}
      {#if panes.dropTarget === "center"}
        {@render dropHint()}
      {/if}
    </div>
  </div>

  {#if can.rail}
    <CompanionRail />
  {:else if !layout.mobile}
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div
      class="relative h-full shrink-0 overflow-clip {still
        ? ''
        : 'transition-[width] duration-200'}"
      style="width: {rightShown ? `calc(${panelWidth}px + 2 * var(--pane-gap))` : 'var(--pane-gap)'}; {rightAccent}"
      inert={!rightShown}
      data-unfocused={panes.focused === "right" ? undefined : true}
      onpointerdowncapture={(event) => focusFrom(event, "right")}
    >
      <div
        bind:this={paneFrame}
        class="relative flex h-full p-(--pane-gap)"
        style="width: calc({panelWidth}px + 2 * var(--pane-gap))"
      >
        <div
          role="separator"
          aria-orientation="vertical"
          class="absolute inset-y-0 left-0 z-30 w-(--pane-gap) cursor-col-resize {rightShown ? '' : 'hidden'}"
          {@attach resizeHandle({
            axis: "x",
            invert: true,
            value: () => panelWidth,
            min: MIN_SIDE_WIDTH,
            max: () => sideRoom - leftMin,
            onResize: (value) => {
              rightWidth = value;
              if (expanded && pinned) leftWidth = pushed(value, pinned.left, LEFT_MIN_WIDTH);
            },
            onDragging: pinWidths,
          })}
        ></div>
        <div data-veil-card class="relative flex min-w-0 flex-1 flex-col {paneCardClass(backdropShown, rightChat !== null)}">
          {#if rightChat}
            {@render chatBand()}
          {/if}
          <PaneContent
            instant={instantLayout}
            {centerView}
            {terminalCwd}
            onPaneDrag={(dx, done) => dragPanes(dx, done, "right")}
            onTabDrag={dragTab}
            onAgentTabDrag={dragAgentTab}
          />
          {#if panes.dropTarget === "right"}
            {@render dropHint()}
          {/if}
        </div>
      </div>
    </div>
  {/if}
</div>

{#snippet compatNotices()}
  {#each notices as notice (notice)}
    <NoticeCard
      text={t(NOTICE_KEYS[notice], serverStatus.release?.tag ?? "")}
      actionLabel={t(updatesHere(notice) ? "UPDATE_ACTION" : "SETTINGS")}
      onAction={() => {
        dismissNotice(notice);
        noticeAction(notice)?.();
      }}
      onDismiss={() => dismissNotice(notice)}
    />
  {/each}
{/snippet}

{#snippet windowArt(chat: ChatState)}
  <div data-window-art aria-hidden="true" class="behind-status-bar behind-keyboard pointer-events-none absolute inset-0 -z-10">
    {@render art(chat, false)}
  </div>
{/snippet}

{#snippet art(chat: ChatState, still: boolean)}
  {#if modBackground}
    <ModBackdrop mods={chat.mods} effects={chatBackground.effects} {still} />
  {:else}
    <ChatBackdrop id={chatBackground.current} effects={chatBackground.effects} {still} />
  {/if}
{/snippet}

{#snippet stillArt()}
  {#if owner}
    {@render art(owner, true)}
  {/if}
{/snippet}

{#snippet chatBand()}
  {#if veil}
    <div data-veil-band aria-hidden="true" class="behind-status-bar behind-keyboard pointer-events-none absolute inset-0 -z-10">
      <VeilBand tint={veil.tint} opacity={veil.opacity} column={!settings.chatFullWidth} />
    </div>
  {/if}
{/snippet}

{#snippet dropHint()}
  <div
    class="pointer-events-none absolute inset-0 z-40 animate-[drop-overlay-enter_90ms_ease-out] rounded-panel {DROP_BORDER_CLASS}"
  ></div>
{/snippet}

{#snippet centerActions()}
  <PaneViewMenu role="center" all />
  <PaneActions />
{/snippet}
{#snippet menuButton()}
  <TooltipIconButton label={t("MENU")} shortcut="panel.left" onclick={() => (drawer.open = true)}>
    <Menu />
  </TooltipIconButton>
{/snippet}

{#if withDrawer}
  <Drawer
    room={can.rail ? centerWidth : 0}
    open={drawer.showing}
    onDismiss={() => (drawer.open = false)}
    onOpen={paneLayer || !drawerAllowed ? null : () => (drawer.open = true)}
  >
    {@render sideList(true, layout.touch ? null : () => (drawer.open = false), () => (drawer.open = false))}
  </Drawer>
{/if}

{#snippet sideList(drawerMode: boolean, onClose: (() => void) | null, onAfterSelect: () => void)}
  {#if panes.list.kind === "agents"}
    <AgentList
      role={panes.list.role}
      {drawerMode}
      {onClose}
      {onAfterSelect}
    />
  {:else}
    <ChatList
      chat={listChat}
      edits={listControls.edits}
      {drawerMode}
      {onClose}
      onAfterSelect={() => {
        panes.revealList();
        onAfterSelect();
      }}
      onNewTab={(categoryId) => panes.newTab(categoryId, panes.list.role)}
      onOpenSession={(session, background) => panes.openSession(session, panes.list.role, background)}
      onOpenRight={panes.canOpenRight(panes.list.role) ? (session) => panes.openInRight(session) : null}
    />
  {/if}
{/snippet}

<ChatListDialogs edits={listControls.edits} onOpenChat={() => (drawer.open = false)} />

{#if listControls.organizingAgents}
  <OrganizeDialog
    chat={listControls.organizingAgents}
    trash={false}
    onDismiss={() => (listControls.organizingAgents = null)}
    onOpenChat={() => (drawer.open = false)}
  />
{/if}
