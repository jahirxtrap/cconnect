<script lang="ts">
  import Plus from "@lucide/svelte/icons/plus";
  import Square from "@lucide/svelte/icons/square";
  import X from "@lucide/svelte/icons/x";
  import { Dialog } from "bits-ui";
  import { onDestroy, type Snippet } from "svelte";
  import { pushDismiss } from "$lib/app/dismissStack";
  import { holdTitleBarCover, keepOnTitleBar } from "$lib/app/titleBarCover.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { afterPaint } from "$lib/platform/afterPaint";
  import { focusFromKeyboard } from "$lib/ui/keyboardFocus";
  import { ReorderDrag } from "$lib/ui/reorderDrag.svelte";
  import { LIST_VIEWPORT_CLASS, viewportScrollbar } from "$lib/ui/scrollbar";
  import { SECTION_LABEL_CLASS } from "$lib/ui/sectionLabel";
  import { tabPress } from "$lib/ui/tabKeys";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import ChatTabDot from "./ChatTabDot.svelte";
  import { leavingTab } from "./leavingTab.svelte";
  import { TAB_CLOSE_CLASS, TAB_GRID_CLOSE_ICON_SIZE, TAB_PILL_CLASS } from "./paneChrome";
  import type { StripTab } from "./TabStrip.svelte";

  interface Props {
    center: StripTab[];
    right: StripTab[];
    activeId: string | null;
    onSelect: (id: string) => void;
    onClose: (id: string) => void;
    onMove: (id: string, to: number) => void;
    onNew: () => void;
    leading?: Snippet<[string]>;
  }

  const { center, right, activeId, onSelect, onClose, onMove, onNew, leading }: Props = $props();

  let open = $state(false);
  let closingId = $state<string | null>(null);

  $effect(() => {
    if (!open) return;
    const release = pushDismiss(() => (open = false));
    const uncover = holdTitleBarCover();
    return () => {
      release();
      uncover();
    };
  });

  let onceClosed: (() => void) | null = null;

  const closeThen = (work: () => void) => {
    onceClosed = work;
    open = false;
  };

  const leaveThen = (work: () => void) => {
    leavingTab.id = activeId;
    closeThen(() => {
      work();
      leavingTab.id = null;
    });
  };

  onDestroy(() => {
    if (onceClosed) leavingTab.id = null;
  });

  const runOnceClosed = () => {
    const work = onceClosed;
    onceClosed = null;
    if (work) afterPaint(work);
  };

  const pick = (id: string) => (id === activeId ? closeThen : leaveThen)(() => onSelect(id));

  const stays = (tab: StripTab) => tab.id !== closingId;
  const centerTabs = $derived(center.filter(stays));
  const rightTabs = $derived(right.filter(stays));

  const centerDrag = new ReorderDrag(() => centerTabs, (id, to) => onMove(id, to), pick);
  const rightDrag = new ReorderDrag(() => rightTabs, (id, to) => onMove(id, to), pick);

  const groups = $derived(
    [
      { label: t("PANEL_CENTER"), items: centerTabs, drag: centerDrag },
      { label: t("PANEL_RIGHT"), items: rightTabs, drag: rightDrag },
    ].filter((group) => group.items.length),
  );

  const closeTab = (id: string) => {
    if (id !== activeId) return onClose(id);
    closingId = id;
    leaveThen(() => {
      onClose(id);
      closingId = null;
    });
  };
</script>

<TooltipIconButton label={t("TABS")} onclick={() => (open = true)}>
  <span class="relative inline-flex">
    <Square />
    <span class="absolute inset-0 flex items-center justify-center text-label-sm leading-none">
      {Math.max(1, centerTabs.length + rightTabs.length)}
    </span>
  </span>
</TooltipIconButton>

<Dialog.Root bind:open onOpenChangeComplete={(shown) => !shown && runOnceClosed()}>
  <Dialog.Portal>
    <Dialog.Overlay class="fixed inset-0 z-50" />
    <Dialog.Content
      preventBodyPointerEvents={false}
      onOpenAutoFocus={focusFromKeyboard}
      onInteractOutside={keepOnTitleBar}
      class="safe-area above-keyboard fixed inset-0 z-50 flex flex-col bg-background text-on-surface"
      aria-label={t("TABS")}
    >
      <AppTopBar title={t("TABS")}>
        {#snippet navigationIcon()}
          <TooltipIconButton label={t("BACK")} onclick={() => (open = false)}>
            <X />
          </TooltipIconButton>
        {/snippet}
        {#snippet actions()}
          <TooltipIconButton
            label={t("NEW_TAB")}
            onclick={() => {
              onNew();
              open = false;
            }}
          >
            <Plus />
          </TooltipIconButton>
        {/snippet}
      </AppTopBar>
      <div {@attach viewportScrollbar} class="min-h-0 flex-1 overflow-x-hidden overflow-y-auto py-1 {LIST_VIEWPORT_CLASS}">
        {#each groups as group, index (group.label)}
          {#if groups.length > 1}
            <p class="px-1 {index ? 'pt-3' : 'pt-1'} pb-1.5 {SECTION_LABEL_CLASS}">{group.label}</p>
          {/if}
          <div class="grid grid-cols-2 content-start gap-1.5">
            {#each group.items as tab, index (tab.id)}
              {@render card(tab, index, group.drag)}
            {/each}
          </div>
        {/each}
      </div>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>

{#snippet card(tab: StripTab, index: number, drag: ReorderDrag)}
  {const shift = $derived(drag.shiftOf(tab.id, index))}
  <div
    {@attach drag.register(tab.id)}
    role="button"
    tabindex="0"
    onpointerdown={(event) => drag.onPointerDown(event, tab.id)}
    onkeydown={tabPress(() => pick(tab.id), () => closeTab(tab.id))}
    style="transform: translate({shift.x}px, {shift.y}px); z-index: {tab.id === drag.draggingId
      ? 1
      : 0}; transition: {drag.transitionOf(tab.id)}"
    class="ripple {TAB_PILL_CLASS} h-10 gap-1.5 pr-1 pl-3 {tab.id === activeId
      ? 'bg-surface-variant text-on-surface'
      : 'bg-surface text-on-surface-variant'}"
  >
    {#if leading}
      {@render leading(tab.id)}
    {:else}
      <ChatTabDot id={tab.id} />
    {/if}
    <span class="min-w-0 flex-1 truncate text-body-md">{tab.title ?? t("NEW_CHAT")}</span>
    <button
      type="button"
      onpointerdown={(event) => event.stopPropagation()}
      onclick={() => closeTab(tab.id)}
      aria-label={t("CLOSE_TAB")}
      class="{TAB_CLOSE_CLASS} size-7"
    >
      <X size={TAB_GRID_CLOSE_ICON_SIZE} />
    </button>
  </div>
{/snippet}
