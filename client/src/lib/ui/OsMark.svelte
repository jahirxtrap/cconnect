<script lang="ts">
  import { osIcon } from "$lib/design/osIcons";
  import type { IconSource } from "./icons";

  interface Props {
    os: string | null | undefined;
    fallback: IconSource;
  }

  const { os, fallback: Fallback }: Props = $props();

  const OsIcon = $derived(osIcon(os));
</script>

{#if OsIcon}
  <OsIcon class="size-4.5 shrink-0" aria-hidden="true" />
{:else}
  <Fallback size={18} class="shrink-0 text-on-surface-variant" />
{/if}
