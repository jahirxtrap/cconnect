<script lang="ts">
  import CornerDownRight from "@lucide/svelte/icons/corner-down-right";
  import PenLine from "@lucide/svelte/icons/pen-line";
  import type { SuggestionItem, SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { OUTLINE_CLASS } from "./Button.svelte";

  interface Props {
    items: SuggestionItem[];
    onSelect?: SuggestionPicker | null;
    class?: string;
  }

  const { items, onSelect = null, class: className = "" }: Props = $props();
</script>

<div class="flex w-full flex-wrap gap-(--chat-gap-sm) {className}">
  {#each items as item, index (index)}
    {@const off = !onSelect || (item.mode === "send" && !onSelect.sends)}
    <button
      type="button"
      disabled={off}
      onclick={() => onSelect?.pick(item)}
      class="inline-flex max-w-full cursor-pointer items-center gap-1.5 rounded-xl {OUTLINE_CLASS} px-3 py-(--chat-pad-sm) text-left text-body-sm transition-colors select-none enabled:hover:bg-hover disabled:cursor-default disabled:text-on-surface-variant"
    >
      {#if item.mode === "draft"}
        <PenLine size={14} class="shrink-0 {off ? 'text-on-surface-variant' : 'text-accent'}" />
      {:else}
        <CornerDownRight size={14} class="shrink-0 {off ? 'text-on-surface-variant' : 'text-accent'}" />
      {/if}
      <span class="min-w-0">{item.text}</span>
    </button>
  {/each}
</div>
