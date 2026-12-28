<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import Pressable from "./Pressable.svelte";
  import SelectionDot from "./SelectionDot.svelte";

  interface Props {
    label: string;
    selected: boolean;
    onclick: () => void;
    subtitle?: string | null;
    enabled?: boolean;
    mono?: boolean;
    labelFont?: string | null;
    depth?: number;
    trailing?: Snippet;
  }

  const {
    label,
    selected,
    onclick,
    subtitle,
    enabled = true,
    mono = false,
    labelFont = null,
    depth = 0,
    trailing,
  }: Props = $props();

  const DEPTH_INDENT = 16;

  const reveal = (row: HTMLElement) => {
    if (untrack(() => selected)) row.scrollIntoView({ block: "center" });
  };
</script>

<div {@attach reveal} style={depth ? `padding-left: ${depth * DEPTH_INDENT}px` : undefined}>
  <Pressable
    {onclick}
    {enabled}
    hover={false}
    class="flex min-h-10 w-full items-center gap-3 rounded-md py-2 pl-3 {trailing ? 'pr-1' : 'pr-3'} {selected
      ? 'bg-accent-soft'
      : 'enabled:hover:bg-hover'} {enabled ? '' : 'opacity-40'}"
  >
    <SelectionDot {selected} />
    <div class="min-w-0 flex-1">
      <p
        class="truncate text-item-title {mono ? 'font-mono' : ''} {selected
          ? 'text-accent'
          : 'text-on-surface'}"
        style={labelFont ? `font-family: ${labelFont}` : undefined}
      >
        {label}
      </p>
      {#if subtitle}
        <p class="truncate text-body-sm text-on-surface-variant">{subtitle}</p>
      {/if}
    </div>
    {#if trailing}
      <div class="flex shrink-0 items-center">{@render trailing()}</div>
    {/if}
  </Pressable>
</div>
