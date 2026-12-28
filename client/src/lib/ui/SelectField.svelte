<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import type { Snippet } from "svelte";
  import MenuOptions from "./MenuOptions.svelte";
  import PopupMenu from "./PopupMenu.svelte";
  import { FIELD_ACTIONS_CLASS, FIELD_ACTIONS_GAP, FIELD_BOX_CLASS, FIELD_LABEL_CLASS } from "./field";
  import type { SelectOption } from "./SelectDialog.svelte";
  import TrailingIcon from "./TrailingIcon.svelte";

  interface Props {
    label: string;
    selected: string;
    options?: SelectOption[];
    enabled?: boolean;
    shown?: string | null;
    onSelect?: (value: string) => void;
    onclick?: (() => void) | null;
    class?: string;
    trailing?: Snippet;
  }

  const {
    label,
    selected,
    options = [],
    enabled = true,
    shown = null,
    onSelect,
    onclick = null,
    class: className = "",
    trailing,
  }: Props = $props();

  const BOX_CLASS = `${FIELD_BOX_CLASS} ring-transparent select-none`;

  let open = $state(false);
  let actionsWidth = $state(0);

  const display = $derived(shown ?? options.find((option) => option.value === selected)?.label ?? selected);
  const actionsReserve = $derived(
    actionsWidth ? `margin-right: ${actionsWidth + FIELD_ACTIONS_GAP}px` : "",
  );
</script>

<div class="{enabled ? '' : 'opacity-40'} {className}">
  {#if label}
    <p class={FIELD_LABEL_CLASS}>{label}</p>
  {/if}
  {#snippet content()}
    <span style={actionsReserve} class="min-h-[1lh] min-w-0 flex-1 truncate text-left text-body-md">
      {display}
    </span>
    <span bind:clientWidth={actionsWidth} class={FIELD_ACTIONS_CLASS}>
      {@render trailing?.()}
      {#if enabled}
        <TrailingIcon icon={ChevronDown} />
      {/if}
    </span>
  {/snippet}
  {#if onclick}
    <button type="button" disabled={!enabled} {onclick} class="{BOX_CLASS} enabled:cursor-pointer">
      {@render content()}
    </button>
  {:else if !enabled}
    <div class={BOX_CLASS}>{@render content()}</div>
  {:else}
    <PopupMenu
      {open}
      matchTriggerWidth
      triggerClass="{BOX_CLASS} cursor-pointer data-[state=open]:ring-accent"
      onOpenChange={(value) => (open = value)}
    >
      {#snippet trigger()}
        {@render content()}
      {/snippet}
      <MenuOptions
        {options}
        {selected}
        onSelect={(value) => {
          onSelect?.(value);
          open = false;
        }}
      />
    </PopupMenu>
  {/if}
</div>
