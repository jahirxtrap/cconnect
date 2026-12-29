<script lang="ts">
  import type { LineCounts } from "$lib/data/diffLines";

  const { added, removed }: LineCounts = $props();
</script>

{#if added}<span class="text-green">+{added}</span>{/if}
{#if removed}<span class="text-red">-{removed}</span>{/if}
