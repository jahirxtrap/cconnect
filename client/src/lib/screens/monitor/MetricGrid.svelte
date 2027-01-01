<script lang="ts" generics="T">
  import type { Snippet } from "svelte";
  import { evenColumns, gridOf, isNarrow } from "./cardGrid";
  import type { Measured } from "./metrics";

  interface Props {
    items: Measured<T>[];
    width: number;
    card: Snippet<[Measured<T>]>;
  }

  const { items, width, card }: Props = $props();

  const NARROW_COLUMNS = 2;
  const COLUMNS = { wide: 4, other: 3 };

  const columns = $derived(
    isNarrow(width) ? Math.min(items.length, NARROW_COLUMNS) : evenColumns(items.length, width, COLUMNS),
  );
</script>

<div class="grid gap-2.5" style={gridOf(columns)}>
  {#each items as item (item.metric)}
    {@render card(item)}
  {/each}
</div>
