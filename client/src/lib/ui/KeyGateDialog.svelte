<script lang="ts">
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import SecurityKeyDialog from "./SecurityKeyDialog.svelte";

  interface Props {
    gate: KeyGate;
    title?: string;
  }

  const { gate, title }: Props = $props();
</script>

{#if gate.asking}
  <SecurityKeyDialog
    {title}
    rejected={gate.rejected}
    onConfirm={(key) => gate.confirm(key)}
    onDismiss={() => gate.dismiss()}
  />
{/if}
