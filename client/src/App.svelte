<script lang="ts">
  import { BitsConfig } from "bits-ui";
  import { untrack } from "svelte";
  import { dismissAll, dismissOpen } from "$lib/app/dismissStack";
  import { activeScope } from "$lib/app/activeScope.svelte";
  import { rewound } from "$lib/app/historyLedger";
  import { holdAutoscroll, openAsideClicked } from "$lib/app/asideClick";
  import BatteryBorder from "$lib/app/BatteryBorder.svelte";
  import CommandPalette from "$lib/app/CommandPalette.svelte";
  import { commandPalette } from "$lib/app/paletteState.svelte";
  import { navigation } from "$lib/app/navigation.svelte";
  import PageMenu from "$lib/app/PageMenu.svelte";
  import { pageFind } from "$lib/app/pageFind.svelte";
  import RouteScreen from "$lib/app/RouteScreen.svelte";
  import TitleBar from "$lib/app/TitleBar.svelte";
  import CompanionBubble from "$lib/app/CompanionBubble.svelte";
  import ScreenCropper from "$lib/app/ScreenCropper.svelte";
  import ScreenStack from "$lib/app/ScreenStack.svelte";
  import { webCrop } from "$lib/platform/screenCapture.svelte";
  import { chatTerminals } from "$lib/data/chatTerminals.svelte";
  import { isEditing, paneFocus } from "$lib/data/paneFocus.svelte";
  import { settings } from "$lib/data/settings.svelte";
  import { serverDefaults } from "$lib/data/serverDefaults.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { theme } from "$lib/design/theme.svelte";
  import { restorePacks } from "$lib/design/packs/library";
  import { publishNotificationTitles, publishWatchedSessions, silenceNotifications } from "$lib/platform/androidNotify";
  import { listenOpenedLinks } from "$lib/platform/openedLinks";
  import { followSystemClipboard, listenNativeContent } from "$lib/platform/pastedContent";
  import { isDesktop } from "$lib/platform";
  import { can, windowKind } from "$lib/platform/appWindow";
  import { companion } from "$lib/platform/companion.svelte";
  import { desktop } from "$lib/platform/desktop.svelte";
  import { fullscreen } from "$lib/platform/fullscreen.svelte";
  import { watchPresence } from "$lib/platform/discordPresence.svelte";
  import { reportActivity } from "$lib/screens/chat/appActivity.svelte";
  import { mirrorNativeCopy } from "$lib/platform/clipboard";
  import { layout } from "$lib/platform/layout.svelte";
  import { shortcuts, type ShortcutScope } from "$lib/platform/shortcuts.svelte";
  import { useShortcut, useTabShortcuts } from "$lib/platform/useShortcut.svelte";
  import { notifier } from "$lib/services/notifier.svelte";
  import { agentTabs } from "$lib/screens/agents/agentTabs.svelte";
  import CaptureDialog from "$lib/screens/chat/CaptureDialog.svelte";
  import ChatScreen from "$lib/screens/chat/ChatScreen.svelte";
  import { uncoverChatScreen } from "$lib/screens/chat/drawer.svelte";
  import { panes } from "$lib/screens/chat/panes.svelte";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import InstallDialog from "$lib/screens/install/InstallDialog.svelte";
  import { installOffers } from "$lib/screens/install/installOffers.svelte";
  import { monitor } from "$lib/screens/monitor/monitor.svelte";
  import PackOfferDialog from "$lib/screens/packs/PackOfferDialog.svelte";
  import { takePacks } from "$lib/screens/packs/packIntake";
  import { packOffers } from "$lib/screens/packs/packOffers.svelte";
  import ViewingContent from "$lib/screens/chat/ViewingContent.svelte";
  import ExternalLinkDialog from "$lib/ui/ExternalLinkDialog.svelte";
  import FindBar from "$lib/ui/FindBar.svelte";
  import FloatNoticeDock from "$lib/ui/FloatNoticeDock.svelte";
  import PasswordPromptDialog from "$lib/ui/PasswordPromptDialog.svelte";
  import TransfersDialogs from "$lib/ui/TransfersDialogs.svelte";
  import TransfersPanel from "$lib/ui/TransfersPanel.svelte";
  import QrCameraOverlay from "$lib/ui/QrCameraOverlay.svelte";
  import { opensDropped } from "$lib/ui/fileDrop";
  import { followMediaTabs } from "$lib/ui/mediaDeck.svelte";
  import { outsideLinks } from "$lib/ui/outsideLinks.svelte";

  theme.start();
  followSystemClipboard();
  void restorePacks();
  layout.start();
  navigation.start();
  tabs.start();
  agentTabs.start();
  panes.start();
  serverStatus.start();
  listenNativeContent(can.services ? takePacks : null, () => {
    navigation.navigate("/");
    if (panes.onTool && panes.focusedTab) panes.reveal(panes.focusedTab.id);
  });
  if (can.services) {
    listenOpenedLinks((link) => installOffers.offerLink(link));
    notifier.start({
      uncover: async () => {
        await fullscreen.leave();
        navigation.leaveViewing();
        await dismissAll();
        await rewound();
      },
      activate: (tabId) => {
        uncoverChatScreen();
        panes.reveal(tabId);
      },
      reveal: (session, environmentId) => {
        uncoverChatScreen();
        panes.revealSession(session, environmentId);
      },
      holds: (tabId) => [...tabs.list, ...agentTabs.list].some((tab) => tab.id === tabId),
      tabOf: (chat) => [...tabs.list, ...agentTabs.list].find((tab) => tab.id === chat || tab.sessionId === chat)?.id ?? null,
    });
    $effect(() => notifier.look(navigation.route === "/" ? panes.chatsInView() : []));
    void companion.returns((tabId) => panes.reveal(tabId));
    $effect(() => publishNotificationTitles());
    $effect(() => publishWatchedSessions());
    if (companion.keepable) $effect(() => companion.keepAlive(settings.companionKeepAlive));
    watchPresence();
  }
  followMediaTabs({
    open: () => [...tabs.list, ...agentTabs.list].map((tab) => tab.id),
    shown: () => panes.chatsInView().map((chat) => chat.tabId),
  });
  let chatOpenMode = settings.chatOpenMode;
  $effect(() => {
    const kept = new Set(settings.chatOpenMode === "terminal" ? [...tabs.list, ...agentTabs.list].map((tab) => tab.id) : []);
    const switched = chatOpenMode !== settings.chatOpenMode;
    const leaving = switched && settings.chatOpenMode !== "terminal";
    chatOpenMode = settings.chatOpenMode;
    if (!switched && !chatTerminals.tabIds.some((id) => !kept.has(id))) return;
    untrack(() => {
      chatTerminals.keepOnly(kept);
      if (!switched) return;
      agentTabs.opened().forEach((chat) => chat.reloadTranscript());
      if (leaving) tabs.list.forEach((tab) => tabs.stateFor(tab).reloadTranscript());
    });
  });
  $effect(() => {
    const held = [
      ...tabs.list.filter((tab) => chatTerminals.of(tab.id)).map((tab) => [tab.id, tabs.stateFor(tab)] as const),
      ...agentTabs.list.filter((tab) => chatTerminals.of(tab.id)).map((tab) => [tab.id, agentTabs.stateFor(tab)] as const),
    ];
    for (const [id, chat] of held) {
      const listed = chat.listedEntry;
      untrack(() => chatTerminals.announce(id, chat, listed));
    }
  });
  void desktop.start();
  if (windowKind === "companion") {
    void companion.listen((chat) => panes.reveal(tabs.list.find((tab) => tab.sessionId === chat)?.id ?? chat));
    companion.serve();
    $effect(() => {
      if (!companion.serving) {
        silenceNotifications();
        return;
      }
      publishNotificationTitles();
      publishWatchedSessions();
    });
  }

  useTabShortcuts("chat", {
    create: () => panes.newFocused(),
    close: () => panes.closeFocused(),
    step: (delta) => panes.selectSibling(delta),
    move: (delta) => panes.moveFocused(delta),
    pick: (digit) => panes.selectDigit(digit),
  });
  useShortcut("window.fullscreen", () => void desktop.toggleFullscreen());
  useShortcut("window.refresh", () => {
    desktop.refreshTick++;
  });
  useShortcut("window.find", () => pageFind.show(), () => isDesktop);
  useShortcut("window.commands", () => {
    if (layout.mobile) return false;
    commandPalette.open = !commandPalette.open;
  });

  const scopeChain = (): ShortcutScope[] => {
    if (dismissOpen()) return ["global"];
    const scope = activeScope();
    return scope === "global" ? ["global"] : [scope, "global"];
  };

  const onKeydown = (event: KeyboardEvent) => {
    if (event.isComposing) return;
    if (event.defaultPrevented) return;
    if (event.key === "Escape") {
      if (navigation.close()) {
        event.preventDefault();
        return;
      }
      if (navigation.route !== "/") navigation.back();
      return;
    }
    const control = event.ctrlKey || event.metaKey;
    if (!control && !event.altKey && event.key.length === 1 && !isEditing()) {
      paneFocus.focusActive();
      return;
    }
    if (!control && !event.altKey && isEditing()) return;
    if (shortcuts.handle(event, scopeChain())) event.preventDefault();
  };

  const holdDropped = (event: DragEvent) => {
    if (opensDropped(event)) event.preventDefault();
  };

  $effect(() => {
    const holdPageZoom = (event: WheelEvent) => {
      if (event.ctrlKey) event.preventDefault();
    };
    const holdGesture = (event: Event) => event.preventDefault();
    window.addEventListener("wheel", holdPageZoom, { passive: false });
    window.addEventListener("gesturestart", holdGesture);
    return () => {
      window.removeEventListener("wheel", holdPageZoom);
      window.removeEventListener("gesturestart", holdGesture);
    };
  });

  $effect(() => {
    theme.environmentAccent = backend.active?.accent ?? null;
  });

  $effect(() => {
    document.documentElement.toggleAttribute("data-bare-scroll", windowKind === "companion" && !settings.companionScrollbars);
  });

  $effect(() => companion.paint());

  const rootSize = $derived(
    companion.collapsed
      ? `width: ${companion.collapsed.width}px; height: ${companion.collapsed.height}px`
      : "height: calc(100% - var(--keyboard, 0px))",
  );

  $effect(() => {
    void backend.activeId;
    monitor.setActive(
      navigation.route === "/monitor" || panes.shows("monitor"),
    );
  });

  $effect(() => {
    if (serverDefaults.revision > 0) tabs.refreshDefaults();
  });

  reportActivity();
  outsideLinks.watch();
</script>

<svelte:window
  onkeydown={onKeydown}
  oncopy={mirrorNativeCopy}
  oncut={mirrorNativeCopy}
  ondragover={holdDropped}
  ondrop={holdDropped}
  onclickcapture={openAsideClicked}
  onclick={outsideLinks.holdClick}
  onmousedown={holdAutoscroll}
  onauxclick={openAsideClicked}
/>

<BitsConfig defaultPortalTo={fullscreen.portalTarget}>
  {#if desktop.titleBar}
    <TitleBar />
  {/if}
  <div class="safe-area relative bg-background text-on-background" style={rootSize}>
    <ScreenStack open={!navigation.chatActive && !navigation.centered}>
      <ChatScreen />
      {#snippet over()}
        <RouteScreen />
      {/snippet}
    </ScreenStack>
  </div>

  <BatteryBorder />

  {#if companion.docked}
    <CompanionBubble />
  {/if}

  {#if webCrop.source}
    <ScreenCropper source={webCrop.source} onPick={(area) => webCrop.pick(area)} class="z-100" />
  {/if}

  {#if commandPalette.open}
    <CommandPalette onDismiss={() => (commandPalette.open = false)} />
  {/if}

  {#if !desktop.statusBar}
    <TransfersPanel />
  {/if}
  <TransfersDialogs />
  <PasswordPromptDialog />

  <FloatNoticeDock />

  {#if pageFind.open}
    <FindBar
      bind:card={pageFind.bar}
      query={pageFind.query}
      found={pageFind.found}
      request={pageFind.request}
      onQuery={(value) => pageFind.edit(value)}
      onStep={(forward) => pageFind.step(forward)}
      onClose={() => pageFind.close()}
      class="fixed top-[calc(var(--safe-top)+0.75rem)] right-3.5 z-40"
    />
  {/if}

  <QrCameraOverlay />

  <PageMenu />

  <CaptureDialog />

  {#if packOffers.current}
    {#key packOffers.current.id}
      <PackOfferDialog offer={packOffers.current} onDismiss={() => packOffers.dismiss()} />
    {/key}
  {/if}

  {#if installOffers.current}
    {#key installOffers.current.id}
      <InstallDialog request={installOffers.current.request} onDismiss={() => installOffers.dismiss()} />
    {/key}
  {/if}

  {#if navigation.viewing}
    <ViewingContent
      viewing={navigation.viewing}
      onChange={(viewing) => (navigation.viewing = viewing)}
      onClose={() => navigation.closeViewing()}
    />
  {/if}

  {#if outsideLinks.asked}
    <ExternalLinkDialog url={outsideLinks.asked} onDismiss={() => (outsideLinks.asked = null)} />
  {/if}
</BitsConfig>
