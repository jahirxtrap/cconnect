<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import X from "@lucide/svelte/icons/x";
  import { textOn } from "$lib/design/contrast";
  import { theme } from "$lib/design/theme.svelte";
  import { SWATCH_CLASS, swatchState } from "./swatch";
  import TooltipWrap from "./TooltipWrap.svelte";

  interface Props {
    label: string;
    color?: string | null;
    selected: boolean;
    onclick: () => void;
  }

  const { label, color = null, selected, onclick }: Props = $props();
</script>

<TooltipWrap {label} class="flex">
  <button
    type="button"
    aria-label={label}
    {onclick}
    class="{SWATCH_CLASS} {color ? '' : 'bg-surface-variant text-on-surface-variant'} {swatchState(selected)}"
    style={color ? `background: ${color}; color: ${textOn(color, theme.current.colors)}` : undefined}
  >
    {#if selected}
      <Check size={20} />
    {:else if !color}
      <X size={18} />
    {/if}
  </button>
</TooltipWrap>
