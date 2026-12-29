<script lang="ts">
  import { closeDatabaseObject, openedObject } from "$lib/app/viewer.svelte";
  import DatabaseObjectView from "./DatabaseObjectView.svelte";

  interface Props {
    expandable?: boolean;
  }

  const { expandable = true }: Props = $props();

  const full = $derived(openedObject.full && expandable);
</script>

{#if openedObject.connection}
  <DatabaseObjectView
    connection={openedObject.connection}
    database={openedObject.database}
    schema={openedObject.schema}
    name={openedObject.name}
    kind={openedObject.kind}
    embedded={!full}
    onExpand={expandable && !full ? () => (openedObject.full = true) : null}
    onClose={closeDatabaseObject}
  />
{/if}
