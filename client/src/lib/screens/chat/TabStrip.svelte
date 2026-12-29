<script lang="ts">
  import Plus from "@lucide/svelte/icons/plus";
  import X from "@lucide/svelte/icons/x";
  import type { Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import { StripDrag } from "$lib/ui/stripDrag.svelte";
  import { tabKeys, tabPress } from "$lib/ui/tabKeys";
  import ChatTabDot from "./ChatTabDot.svelte";
  import { leavingTab } from "./leavingTab.svelte";
  import {
    PANE_HEADER_CLASS,
    PANE_SUB_CLASS,
    paneDim,
    paneTabClass,
    TAB_CLOSE_CLASS,
    TAB_CLOSE_ICON_SIZE,
    TAB_PILL_CLASS,
    tabSizeClass,
  } from "./paneChrome";
  import { startPaneDrag, type PaneDrag } from "./paneDrag";
  import { panes } from "./panes.svelte";
  import { usePaneTail } from "./paneSurface";
  import TabSound from "./TabSound.svelte";

  export interface StripTab {
    id: string;
    title?: string | null;
  }

  interface Props {
    items: StripTab[];
    activeId: string | null;
    onSelect: (id: string) => void;
    onNew?: () => void;
    newNeedsServer?: boolean;
    newShortcut?: string;
    onClose: (id: string) => void;
    onMove?: (id: string, index: number) => void;
    onDrop?: () => void;
    onPaneDrag?: PaneDrag;
    onTabDrag?: (id: string, pointerX: number) => boolean;
    group?: string;
    newLabel?: string;
    emptyTitle?: string;
    dot?: boolean;
    sub?: boolean;
    focused?: boolean;
    trailing?: Snippet;
    leading?: Snippet<[string]>;
    lead?: Snippet;
  }

  const {
    items,
    activeId,
    onSelect,
    onNew,
    newNeedsServer = false,
    newShortcut,
    onClose,
    onMove,
    onDrop,
    onPaneDrag,
    onTabDrag,
    group = "tabs",
    newLabel,
    emptyTitle,
    dot = true,
    sub = false,
    focused = false,
    trailing,
    leading,
    lead,
  }: Props = $props();

  const SPACING = 4;
  const HALF = 2;

  let strip = $state<HTMLDivElement | null>(null);
  let plus = $state<HTMLDivElement | null>(null);

  const marked = $derived(items.some((tab) => tab.id === leavingTab.next) ? leavingTab.next : activeId);

  const drag = new StripDrag(() => ({
    group,
    strip,
    onMove,
    onSelect,
    onDrop,
    onCross: onTabDrag ? (id, x) => (onTabDrag(id, x) ? "joined" : "stay") : undefined,
  }));

  const tailOf = usePaneTail();
  const tail = $derived(tailOf());
  const dimmed = $derived(!focused && !sub && panes.split);
  const held = $derived(drag.held);
  const mine = $derived(held !== "" && items.some((tab) => tab.id === held));

  const plusShift = $derived.by(() => {
    if (!mine || !plus) return 0;
    const right = drag.centerOf(held) + drag.widthOf(held) / HALF + drag.dx;
    return Math.max(0, right + SPACING - plus.offsetLeft);
  });

  let count = 0;

  $effect(() => {
    const id = marked;
    const closed = items.length < count;
    count = items.length;
    if (id !== null && !(closed && drag.shows(id))) drag.reveal(id);
  });
</script>

<div role="presentation" onpointerdown={(event) => startPaneDrag(event, onPaneDrag)} class={sub && !tail ? PANE_SUB_CLASS : `${PANE_HEADER_CLASS} ${paneDim(dimmed)}`}>
  {#if lead}
    <div class="flex shrink-0 items-center">{@render lead()}</div>
  {/if}
  <div
    bind:this={strip}
    {@attach hscrollbar({ wheel: true })}
    {@attach tabKeys}
    role="tablist"
    data-strip={group}
    class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 items-center gap-1"
  >
    {#each items as tab (tab.id)}
      {const active = $derived(tab.id === marked)}
      {const dragging = $derived(tab.id === held)}
      <div
        {@attach drag.register(tab.id)}
        data-tab={tab.id}
        role="tab"
        tabindex="0"
        aria-selected={active}
        aria-keyshortcuts="Delete"
        onpointerdown={(event) => drag.onPointerDown(event, tab.id)}
        onkeydown={tabPress(() => onSelect(tab.id), () => onClose(tab.id))}
        style="transform: translateX({dragging ? drag.dx : 0}px); z-index: {dragging ? 1 : 0}"
        class="{TAB_PILL_CLASS} shrink-0 gap-2 {tabSizeClass(sub)} {paneTabClass(active, focused)}"
      >
        {#if leading}
          {@render leading(tab.id)}
        {:else if dot}
          <ChatTabDot id={tab.id} />
        {/if}
        <span class="min-w-0 flex-1 truncate">{tab.title ?? emptyTitle ?? t("NEW_CHAT")}</span>
        <TabSound id={tab.id} size={TAB_CLOSE_ICON_SIZE} class="-mr-2 size-5" />
        <button
          type="button"
          onpointerdown={(event) => event.stopPropagation()}
          onclick={() => onClose(tab.id)}
          aria-label={t("CLOSE_TAB")}
          class="{TAB_CLOSE_CLASS} size-5"
        >
          <X size={TAB_CLOSE_ICON_SIZE} />
        </button>
      </div>
    {/each}
    {#if onNew}
      <div bind:this={plus} style="transform: translateX({plusShift}px)" class="flex shrink-0 items-center">
        <TooltipIconButton
          label={newLabel ?? t("NEW_TAB")}
          shortcut={newShortcut}
          needsServer={newNeedsServer}
          onclick={onNew}
        >
          <Plus />
        </TooltipIconButton>
      </div>
    {/if}
  </div>
  {#if trailing}
    <div class="flex min-w-0 shrink items-center">{@render trailing()}</div>
  {/if}
  {@render tail?.()}
</div>
