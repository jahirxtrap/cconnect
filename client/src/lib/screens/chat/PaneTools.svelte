<script lang="ts">
  import X from "@lucide/svelte/icons/x";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import { tabKeys, tabPress } from "$lib/ui/tabKeys";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import PaneActions from "./PaneActions.svelte";
  import { PANE_HEADER_CLASS, paneDim } from "./paneChrome";
  import { startPaneDrag, type PaneDrag } from "./paneDrag";
  import { panes } from "./panes.svelte";
  import { paneRole } from "./paneSurface";
  import { paneViews } from "./paneViews.svelte";
  import PaneViewMenu from "./PaneViewMenu.svelte";

  interface Props {
    tools?: boolean;
    onPaneDrag?: PaneDrag;
  }

  const { tools = true, onPaneDrag }: Props = $props();

  const role = paneRole() ?? "right";
  const bar = paneViews.of(role);
  const drag = bar.barDrag;
  const dimmed = $derived(panes.split && panes.focused !== role);
  const held = $derived(drag.held);

  $effect(() => {
    const kind = panes.viewAt(role);
    if (tools && paneViews.bar.some((view) => view.kind === kind)) drag.reveal(kind);
  });
</script>

{#snippet actions()}
  {#if !layout.mobile || role === "right"}
    <PaneViewMenu all={!tools} />
  {/if}
  {#if role === "center"}
    <PaneActions />
  {:else if layout.mobile}
    <TooltipIconButton label={t("CLOSE")} shortcut="panel.right" onclick={() => panes.setOpen(false)}>
      <X />
    </TooltipIconButton>
  {/if}
{/snippet}

{#if tools}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div onpointerdown={(event) => startPaneDrag(event, onPaneDrag)} class="{PANE_HEADER_CLASS} {paneDim(dimmed)}">
    <div
      {@attach bar.strip}
      {@attach hscrollbar({ wheel: true })}
      {@attach tabKeys}
      role="tablist"
      data-strip={bar.group}
      class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 items-center gap-0.5"
    >
      {#each paneViews.bar as view (view.kind)}
        {const active = $derived(panes.viewAt(role) === view.kind)}
        {const dragging = $derived(view.kind === held)}
        <TooltipIconButton
          {@attach drag.register(view.kind)}
          label={t(view.label)}
          selected={active}
          data-tab={view.kind}
          role="tab"
          aria-selected={active}
          onpointerdown={(event: PointerEvent) => drag.onPointerDown(event, view.kind)}
          onkeydown={tabPress(() => panes.setView(role, view.kind))}
          style="transform: translateX({dragging ? drag.dx : 0}px); z-index: {dragging ? 1 : 0}"
          class={drag.dragging ? "pointer-events-none" : ""}
        >
          <view.icon />
        </TooltipIconButton>
      {/each}
    </div>
    <div class="flex items-center">{@render actions()}</div>
  </div>
{:else}
  <div class="flex shrink-0 items-center">{@render actions()}</div>
{/if}
