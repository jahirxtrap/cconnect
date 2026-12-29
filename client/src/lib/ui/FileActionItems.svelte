<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import MenuItem from "./MenuItem.svelte";
  import MenuSub from "./MenuSub.svelte";
  import { FILE_ACTION_LOOK, inFileOrder, type FileActionEntry } from "./sharedFileActions";

  interface Props {
    actions: FileActionEntry[];
  }

  const { actions }: Props = $props();
</script>

{@render entries(actions)}

{#snippet entries(list: FileActionEntry[])}
  {#each inFileOrder(list) as action (action.id)}
    {const look = $derived(FILE_ACTION_LOOK[action.id])}
    {const items = $derived(action.items)}
    {#if items}
      <MenuSub icon={look.icon} text={t(look.label)}>
        {@render entries(items)}
      </MenuSub>
    {:else}
      <MenuItem icon={look.icon} text={t(look.label)} danger={action.id === "delete"} onclick={() => void action.run()} />
    {/if}
  {/each}
{/snippet}
