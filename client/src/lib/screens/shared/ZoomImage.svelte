<script lang="ts">
  import { imageSrc, type FileFailure } from "$lib/services/mediaSource";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import ZoomPane from "$lib/ui/ZoomPane.svelte";

  interface Props {
    url: string;
    fallback: string | null;
    name: string;
    active?: boolean;
    onerror: (reason?: FileFailure) => void;
    onmenu?: (event: MouseEvent) => void;
  }

  const { url, fallback, name, active = true, onerror, onmenu }: Props = $props();

  let loadedFor = $state<string | null>(null);
</script>

<ZoomPane class="min-h-0 flex-1" {active}>
  <img
    {@attach imageSrc(() => ({ url, fallback, onload: () => (loadedFor = url), onerror }))}
    alt={name}
    draggable="false"
    oncontextmenu={onmenu}
    class="h-full w-full object-contain"
  />
  {#if loadedFor !== url}
    <CenteredProgress class="absolute inset-0" />
  {/if}
</ZoomPane>
