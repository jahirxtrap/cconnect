<script lang="ts">
  import { START_ELLIPSIS_CLASS } from "./ellipsis";
  import type { IconSource } from "./icons";

  interface Props {
    label: string;
    value: string;
    path?: boolean;
    icon?: IconSource;
    class?: string;
  }

  const { label, value, path = false, icon: IconComponent, class: className = "" }: Props = $props();
</script>

<div class="flex h-8 items-center gap-2 {className}">
  {#if IconComponent}
    <IconComponent size={16} class="shrink-0 text-on-surface-variant" />
  {/if}
  <span class="shrink-0 text-body-sm text-on-surface-variant select-none">{label}</span>
  {#if path}
    <span class="min-w-0 flex-1 text-right whitespace-nowrap {START_ELLIPSIS_CLASS} text-body-sm"><bdi>{value}</bdi></span>
  {:else}
    <span class="min-w-0 flex-1 truncate text-right text-body-sm">{value}</span>
  {/if}
</div>
