<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import X from "@lucide/svelte/icons/x";
  import { untrack } from "svelte";
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { dockSpot } from "./dockArea.svelte";
  import FloatDock from "./FloatDock.svelte";
  import {
    FLOAT_PANEL_WIDTH,
    FLOAT_SURFACE_CLASS,
    LIST_HEAD_ACTION_CLASS,
    LIST_HEAD_CLASS,
    MENU_HEAD_CLASS,
    MENU_SCROLL_CLASS,
  } from "./menuSurface";
  import { PANEL_EASING, TOGGLE_MS } from "./motion";
  import ProgressRing from "./ProgressRing.svelte";
  import { viewportScrollbar } from "./scrollbar";
  import TooltipIconButton from "./TooltipIconButton.svelte";
  import TransferList from "./TransferList.svelte";

  interface Box {
    width: number;
    height: number;
    radius: number;
  }

  const items = $derived(transfers.items);
  const running = $derived(transfers.pending.length);

  let panelHeight = $state(0);
  let surface = $state<HTMLDivElement | null>(null);
  let from: Box | null = null;

  const boxOf = (node: HTMLElement): Box => {
    const rect = node.getBoundingClientRect();
    const radius = parseFloat(getComputedStyle(node).borderTopLeftRadius) || 0;
    return { width: rect.width, height: rect.height, radius: Math.min(radius, rect.height / 2) };
  };

  const frame = (box: Box) => ({ width: `${box.width}px`, height: `${box.height}px`, borderRadius: `${box.radius}px` });

  $effect.pre(() => {
    void transfers.collapsed;
    const node = untrack(() => surface);
    from = node ? boxOf(node) : null;
  });

  $effect(() => {
    void transfers.collapsed;
    const node = untrack(() => surface);
    const start = from;
    from = null;
    if (!node || !start) return;
    node.animate([frame(start), frame(boxOf(node))], { duration: TOGGLE_MS, easing: PANEL_EASING });
  });

  $effect(() => {
    layout.transfersInset = items.length ? panelHeight + dockSpot.bottom : 0;
    return () => (layout.transfersInset = 0);
  });
</script>

{#if items.length}
  <FloatDock>
    <div
      bind:this={surface}
      bind:clientHeight={panelHeight}
      class="menu-surface pointer-events-auto overflow-hidden {transfers.collapsed
        ? 'rounded-full bg-float shadow-float'
        : `${FLOAT_PANEL_WIDTH} ${FLOAT_SURFACE_CLASS}`}"
    >
      {#if transfers.collapsed}
        <div class="relative flex h-8 items-center gap-2 pr-1 pl-2">
          <button
            type="button"
            onclick={() => (transfers.collapsed = false)}
            aria-label={t("EXPAND")}
            class="absolute inset-0 cursor-pointer transition-colors hover:bg-hover"
          ></button>
          <span class="pointer-events-none relative flex items-center gap-2 text-on-surface-variant">
            {#if running}
              <ProgressRing value={transfers.progress} size={16} stroke={2} />
            {:else}
              <Check size={16} class="shrink-0 text-accent" />
            {/if}
            <span class="text-label-md">{transfers.count}</span>
          </span>
          <button
            type="button"
            onclick={() => transfers.requestClose()}
            aria-label={t("CLOSE")}
            class="relative -ml-1 inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-full text-on-surface-variant transition-colors hover:bg-hover hover:text-on-surface"
          >
            <X size={16} />
          </button>
        </div>
      {:else}
        <div class={MENU_HEAD_CLASS}>
          <div class={LIST_HEAD_CLASS}>
            <p class="min-w-0 flex-1 truncate">{t("TRANSFERS")}</p>
            <span class="flex shrink-0 items-center">
              <span class="px-1.5 text-body-sm text-faint">{transfers.count}</span>
              <TooltipIconButton
                label={t("COLLAPSE")}
                tooltip={false}
                class={LIST_HEAD_ACTION_CLASS}
                onclick={() => (transfers.collapsed = true)}
              >
                <ChevronDown />
              </TooltipIconButton>
              <TooltipIconButton
                label={t("CLOSE")}
                tooltip={false}
                class={LIST_HEAD_ACTION_CLASS}
                onclick={() => transfers.requestClose()}
              >
                <X />
              </TooltipIconButton>
            </span>
          </div>
        </div>

        <div role="list" class="max-h-64 {MENU_SCROLL_CLASS}" {@attach viewportScrollbar}>
          <TransferList />
        </div>
      {/if}
    </div>
  </FloatDock>
{/if}
