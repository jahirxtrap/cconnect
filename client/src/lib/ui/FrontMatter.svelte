<script lang="ts">
  import type { FrontRow } from "$lib/markdown/frontMatter";
  import FrontMatter from "./FrontMatter.svelte";

  interface Props {
    rows: FrontRow[];
  }

  const { rows }: Props = $props();
</script>

<table class="md-front">
  <tbody>
    {#each rows as { name, value }, index (index)}
      <tr>
        <th scope="row">{name}</th>
        <td>
          {#if typeof value === "string"}
            {value}
          {:else}
            <FrontMatter rows={value} />
          {/if}
        </td>
      </tr>
    {/each}
  </tbody>
</table>
