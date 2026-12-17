<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import ArrowRight from "@lucide/svelte/icons/arrow-right";
  import Copy from "@lucide/svelte/icons/copy";
  import Minus from "@lucide/svelte/icons/minus";
  import Pin from "@lucide/svelte/icons/pin";
  import Search from "@lucide/svelte/icons/search";
  import Square from "@lucide/svelte/icons/square";
  import X from "@lucide/svelte/icons/x";
  import { t } from "$lib/i18n/index.svelte";
  import { can, windowKind } from "$lib/platform/appWindow";
  import { companion, COMPANION_RETURN_ICON } from "$lib/platform/companion.svelte";
  import { desktop } from "$lib/platform/desktop.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { shortcuts } from "$lib/platform/shortcuts.svelte";
  import { windowBackdrop } from "$lib/screens/chat/backdrop.svelte";
  import { panes } from "$lib/screens/chat/panes.svelte";
  import AppLogo from "$lib/ui/AppLogo.svelte";
  import { BAR_DIVIDER_CLASS } from "$lib/ui/divider";
  import { dismissMenus, menusOpen } from "$lib/ui/MenuScrim.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { navigation } from "./navigation.svelte";
  import { commandPalette } from "./paletteState.svelte";
  import { TITLE_BAR, titleBarCover } from "./titleBarCover.svelte";
  import TitleBarBattery from "./TitleBarBattery.svelte";
  import TitleBarTransfers from "./TitleBarTransfers.svelte";
  import TitleBarUpdate from "./TitleBarUpdate.svelte";

  const CONTENT_INSET = "calc(var(--pane-gap) + 0.5rem)";
  const WINDOW_BUTTON_CLASS = "flex h-full w-10 cursor-pointer items-center justify-center text-on-surface-variant transition-colors";
  const INTERACTIVE = "button, a, input, [role='menu']";

  let height = $state(0);
  let header = $state<HTMLElement | null>(null);
  let maximizeButton = $state<HTMLButtonElement | null>(null);
  let swallowing = false;

  const commandsHint = $derived(shortcuts.hint("window.commands"));
  const searchable = $derived(desktop.fullBar && titleBarCover.count === 0);

  $effect(() => {
    layout.reserveTop(height);
    return () => layout.reserveTop(0);
  });

  $effect(() => {
    const bar = header;
    const button = maximizeButton;
    if (!desktop.nativeCaption || !bar || !button) return;
    const observer = new ResizeObserver(() => {
      const { left, top, width, height } = button.getBoundingClientRect();
      void desktop.placeMaximize({ x: left, y: top, width, height });
    });
    observer.observe(bar, { box: "device-pixel-content-box" });
    return () => {
      observer.disconnect();
      void desktop.placeMaximize(null);
    };
  });

  const drag = (event: MouseEvent) => {
    if (event.button !== 0 || (event.target as HTMLElement).closest(INTERACTIVE)) return;
    void desktop.drag(event.detail === 2 && can.maximize);
  };

  const swallow = (event: PointerEvent) => {
    swallowing = menusOpen();
    if (!swallowing) return;
    event.preventDefault();
    event.stopPropagation();
    dismissMenus();
  };

  const release = () => {
    if (swallowing) requestAnimationFrame(() => (swallowing = false));
  };

  const swallowFollowUp = (event: Event) => {
    if (!swallowing) return;
    event.preventDefault();
    event.stopPropagation();
  };

  const openSystemMenu = (event: MouseEvent) => {
    if (!desktop.nativeCaption || (event.target as HTMLElement).closest(INTERACTIVE)) return;
    event.preventDefault();
    void desktop.systemMenu();
  };
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<header
  {...TITLE_BAR}
  bind:this={header}
  bind:offsetHeight={height}
  onpointerdowncapture={swallow}
  onpointerupcapture={release}
  onpointercancelcapture={release}
  onclickcapture={swallowFollowUp}
  oncontextmenucapture={swallowFollowUp}
  onmousedown={drag}
  oncontextmenu={openSystemMenu}
  style={windowBackdrop.lookCss || undefined}
  class="pointer-events-auto fixed inset-x-0 top-0 z-85 grid h-8 items-center text-on-surface select-none {windowBackdrop.barClass} {desktop.fullBar
    ? 'grid-cols-[minmax(max-content,1fr)_minmax(0,1fr)_minmax(max-content,1fr)]'
    : 'grid-cols-[minmax(0,1fr)_max-content]'}"
>
  <div style="padding-left: {CONTENT_INSET}" class="flex h-full min-w-0 items-center gap-2 overflow-hidden">
    <AppLogo size={18} companion={windowKind === "companion"} />
    <div class="flex h-full min-w-0 flex-1 flex-wrap-reverse content-end gap-x-2 overflow-hidden">
      <span class="flex h-full items-center text-body-md whitespace-nowrap">{desktop.name ?? t("APP_NAME")}</span>
      <div class="flex h-full items-center gap-1">
        {#if can.routes}
          <TooltipIconButton label={t("BACK")} enabled={navigation.canGoBack} onclick={() => navigation.back()} class="size-6">
            <ArrowLeft />
          </TooltipIconButton>
          <TooltipIconButton label={t("FORWARD")} enabled={navigation.canGoForward} onclick={() => navigation.forward()} class="size-6">
            <ArrowRight />
          </TooltipIconButton>
        {/if}
      </div>
    </div>
  </div>

  {#if desktop.fullBar}
    <div class="min-w-0 px-4">
      {#if searchable}
      <button
        type="button"
        onclick={() => (commandPalette.open = true)}
        class="mx-auto flex h-6 w-full max-w-112 cursor-pointer items-center gap-2 rounded-md bg-surface-variant px-2.5 transition-colors hover:bg-hover"
      >
        <Search size={16} class="shrink-0 text-faint" />
        <span class="min-w-0 flex-1 truncate text-left text-body-md text-faint">{t("COMMANDS_SEARCH")}</span>
        {#if commandsHint}
          <span class="shrink-0 text-caption text-faint">{commandsHint}</span>
        {/if}
      </button>
      {/if}
    </div>
  {/if}

  <div class="flex h-full min-w-0 items-center justify-end gap-2">
    <div class="flex shrink-0 items-center gap-1">
      {#if desktop.statusBar}
        <TitleBarBattery />
        <TitleBarTransfers />
      {/if}
      <TitleBarUpdate />
      {#if can.returns}
        <TooltipIconButton label={t("OPEN_APP", t("APP_NAME"))} onclick={() => void companion.openMain(panes.focusedTab?.id ?? null)} class="size-6">
          <COMPANION_RETURN_ICON />
        </TooltipIconButton>
      {/if}
      <TooltipIconButton
        label={t("WINDOW_ALWAYS_ON_TOP")}
        active={desktop.alwaysOnTop}
        aria-pressed={desktop.alwaysOnTop}
        onclick={() => void desktop.toggleAlwaysOnTop()}
        class="size-6"
      >
        <Pin />
      </TooltipIconButton>
    </div>
    <div class="flex h-full shrink-0 items-center gap-1">
      <span class={BAR_DIVIDER_CLASS}></span>
      <div class="flex h-full">
        {#if can.maximize}
          <button type="button" aria-label={t("WINDOW_MINIMIZE")} onclick={() => void desktop.minimize()} class="{WINDOW_BUTTON_CLASS} hover:bg-hover">
            <Minus size={16} />
          </button>
          <button
            bind:this={maximizeButton}
            type="button"
            aria-label={t(desktop.maximized ? "WINDOW_RESTORE" : "WINDOW_MAXIMIZE")}
            onclick={() => void desktop.toggleMaximize()}
            class="{WINDOW_BUTTON_CLASS} {desktop.maximizeHover ? 'bg-hover' : 'hover:bg-hover'}"
          >
            {#if desktop.maximized}
              <Copy size={14} class="-scale-x-100" />
            {:else}
              <Square size={13} />
            {/if}
          </button>
        {:else if can.collapse}
          <button type="button" aria-label={t("WINDOW_MINIMIZE")} onclick={() => void companion.collapse()} class="{WINDOW_BUTTON_CLASS} hover:bg-hover">
            <Minus size={16} />
          </button>
        {/if}
        <button type="button" aria-label={t("CLOSE")} onclick={() => void desktop.close()} class="{WINDOW_BUTTON_CLASS} hover:bg-red hover:text-on-red">
          <X size={16} />
        </button>
      </div>
    </div>
  </div>
</header>
