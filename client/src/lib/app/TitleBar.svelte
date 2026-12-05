<script lang="ts">
  import Copy from "@lucide/svelte/icons/copy";
  import Minus from "@lucide/svelte/icons/minus";
  import Search from "@lucide/svelte/icons/search";
  import Square from "@lucide/svelte/icons/square";
  import X from "@lucide/svelte/icons/x";
  import { t } from "$lib/i18n/index.svelte";
  import { systemName } from "$lib/platform";
  import { desktop } from "$lib/platform/desktop.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { shortcuts } from "$lib/platform/shortcuts.svelte";
  import { windowBackdrop } from "$lib/screens/chat/backdrop.svelte";
  import { appUpdate } from "$lib/data/appUpdate.svelte";
  import { transfers } from "$lib/data/transfers.svelte";
  import AppLogo from "$lib/ui/AppLogo.svelte";
  import { BAR_DIVIDER_CLASS } from "$lib/ui/divider";
  import { commandPalette } from "./paletteState.svelte";
  import { titleBarCover } from "./titleBarCover.svelte";
  import TitleBarTransfers from "./TitleBarTransfers.svelte";
  import TitleBarUpdate from "./TitleBarUpdate.svelte";

  const TRAFFIC_LIGHTS_INSET = "76px";
  const CONTENT_INSET = "calc(var(--pane-gap) + 0.5rem)";
  const WINDOW_BUTTON_CLASS = "flex h-full w-11.5 cursor-pointer items-center justify-center text-on-surface-variant transition-colors";

  let height = $state(0);

  const apple = systemName() === "macos";
  const commandsHint = $derived(shortcuts.hint("window.commands"));
  const tools = $derived(desktop.fullBar && titleBarCover.count === 0);
  const divided = $derived(tools && (transfers.items.length > 0 || appUpdate.offered));

  $effect(() => {
    layout.reserveTop(height);
    return () => layout.reserveTop(0);
  });

  const drag = (event: MouseEvent) => {
    if (event.button !== 0 || (event.target as HTMLElement).closest("button, a, input, [role='menu']")) return;
    void desktop.drag(event.detail === 2);
  };
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<header
  bind:offsetHeight={height}
  onmousedown={drag}
  style={windowBackdrop.lookCss || undefined}
  class="fixed inset-x-0 top-0 z-85 grid h-8 items-center text-on-surface select-none {windowBackdrop.shown
    ? 'glass-panel'
    : 'bg-background'} {desktop.fullBar
    ? 'grid-cols-[minmax(0,1fr)_minmax(0,30rem)_minmax(0,1fr)]'
    : 'grid-cols-2'}"
>
  <div
    style="padding-left: {apple ? TRAFFIC_LIGHTS_INSET : CONTENT_INSET}"
    class="flex h-full min-w-0 items-center gap-2 overflow-hidden"
  >
    {#if !apple}
      <AppLogo size={18} />
    {/if}
    <span class="truncate text-body-md">{t("APP_NAME")}</span>
  </div>

  {#if desktop.fullBar}
    <div class="min-w-0 px-4">
      {#if tools}
      <button
        type="button"
        onclick={() => (commandPalette.open = true)}
        class="flex h-6 w-full cursor-pointer items-center gap-2 rounded-md bg-surface-variant px-2.5 transition-colors hover:bg-hover"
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

  <div style={apple ? `padding-right: ${CONTENT_INSET}` : undefined} class="flex h-full min-w-0 items-center justify-end gap-2">
    {#if tools}
      <TitleBarTransfers />
      <TitleBarUpdate />
    {/if}
    {#if !apple}
      {#if divided}
        <span class={BAR_DIVIDER_CLASS}></span>
      {/if}
      <div class="flex h-full shrink-0">
        <button type="button" aria-label={t("WINDOW_MINIMIZE")} onclick={() => void desktop.minimize()} class="{WINDOW_BUTTON_CLASS} hover:bg-hover">
          <Minus size={16} />
        </button>
        <button
          type="button"
          aria-label={t(desktop.maximized ? "WINDOW_RESTORE" : "WINDOW_MAXIMIZE")}
          onclick={() => void desktop.toggleMaximize()}
          class="{WINDOW_BUTTON_CLASS} hover:bg-hover"
        >
          {#if desktop.maximized}
            <Copy size={14} class="-scale-x-100" />
          {:else}
            <Square size={13} />
          {/if}
        </button>
        <button type="button" aria-label={t("CLOSE")} onclick={() => void desktop.close()} class="{WINDOW_BUTTON_CLASS} hover:bg-red hover:text-on-red">
          <X size={16} />
        </button>
      </div>
    {/if}
  </div>
</header>
