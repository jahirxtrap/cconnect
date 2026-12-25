<script lang="ts">
  import FindBar from "$lib/ui/FindBar.svelte";
  import type { DocumentTools } from "./documentTools.svelte";

  interface Props {
    tools: DocumentTools;
  }

  const { tools }: Props = $props();
</script>

<FindBar
  query={tools.query}
  found={tools.found}
  request={tools.request}
  onQuery={(value) => void tools.edit(value)}
  onStep={(forward) => void tools.step(forward)}
  onClose={() => tools.close()}
  class="absolute top-3 right-3.5 z-10"
/>
