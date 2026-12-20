<script lang="ts">
  import { untrack } from "svelte";
  import { iconMarkup, type IconSource } from "./icons";

  const { icon: Icon, ...props }: { icon: IconSource; [key: string]: unknown } = $props();

  const markup = $derived.by(() => {
    const icon = Icon;
    const shown = { ...props };
    return untrack(() => iconMarkup(icon, shown));
  });
</script>

{#if markup}
  {@html markup}
{:else}
  <Icon {...props} />
{/if}
