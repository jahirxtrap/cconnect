<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import { DropdownMenu } from "bits-ui";
  import type { Snippet } from "svelte";
  import { paneSections, type PaneSectionId } from "$lib/data/paneSections";
  import { holdFocus, returnFocus } from "./keepFocus";
  import { menuDrill } from "./menuDrill.svelte";
  import { MENU_DIVIDER_CLASS } from "./menuSurface";
  import { SECTION_DIVIDER_CLASS, SECTION_LABEL_CLASS } from "./sectionLabel";

  interface Props {
    id: PaneSectionId;
    label: string;
    count: number;
    onOpen?: () => void;
    children: Snippet;
  }

  const { id, label, count, onOpen, children }: Props = $props();

  const CHEVRON_SIZE = 14;

  const inMenu = menuDrill() !== undefined;
  const bodyId = $props.id();
  const open = $derived(paneSections.shows(id));

  const toggle = () => {
    if (!open) onOpen?.();
    paneSections.show(id, !open);
  };
</script>

{#snippet head(props: Record<string, unknown>)}
  <button
    type="button"
    {...props}
    aria-expanded={open}
    aria-controls={open ? bodyId : undefined}
    class="flex h-7 w-full cursor-pointer items-center rounded-md text-left transition-colors outline-none select-none {inMenu
      ? 'gap-2 px-2.5'
      : 'gap-1 px-1 hover:bg-hover'}"
  >
    <span class="flex size-4 shrink-0 items-center justify-center text-on-surface-variant">
      {#if open}
        <ChevronDown size={CHEVRON_SIZE} />
      {:else}
        <ChevronRight size={CHEVRON_SIZE} />
      {/if}
    </span>
    <span class="min-w-0 flex-1 {SECTION_LABEL_CLASS}">{label}</span>
    <span class="flex shrink-0 justify-center text-caption text-faint {inMenu ? '' : 'w-8'}">{count}</span>
  </button>
{/snippet}

<section class="group/section flex flex-col">
  <div class="{inMenu ? MENU_DIVIDER_CLASS : SECTION_DIVIDER_CLASS} group-first/section:hidden"></div>
  {#if inMenu}
    <DropdownMenu.Item closeOnSelect={false} onSelect={toggle} onmousedown={holdFocus} onfocusin={returnFocus}>
      {#snippet child({ props })}
        {@render head(props)}
      {/snippet}
    </DropdownMenu.Item>
  {:else}
    {@render head({ onclick: toggle })}
  {/if}
  {#if open}
    <div id={bodyId} class="flex flex-col">{@render children()}</div>
  {/if}
</section>
