<script lang="ts">
  import MenuFilter from "./MenuFilter.svelte";
  import MenuItem from "./MenuItem.svelte";
  import type { SelectOption } from "./SelectDialog.svelte";

  interface Props {
    options: SelectOption[];
    selected: string;
    onSelect: (value: string) => void;
  }

  const { options, selected, onSelect }: Props = $props();
</script>

<MenuFilter items={options} labelOf={(option) => option.label}>
  {#snippet children(shown)}
    {#each shown as option (option.value)}
      <MenuItem
        text={option.label}
        description={option.subtitle ?? undefined}
        selected={option.value === selected}
        onclick={() => onSelect(option.value)}
      />
    {/each}
  {/snippet}
</MenuFilter>
