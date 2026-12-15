<script lang="ts">
  import { cropFinish, cropReady, cropSource } from "$lib/platform/screenCapture.svelte";
  import ScreenCropper from "./ScreenCropper.svelte";

  let source = $state<string | null>(null);

  const show = async () => {
    const url = await cropSource();
    const image = new Image();
    image.src = url;
    await image.decode();
    source = url;
    requestAnimationFrame(() => requestAnimationFrame(() => void cropReady()));
  };

  void show();
</script>

{#if source}
  <ScreenCropper {source} onPick={(area) => void cropFinish(area)} />
{/if}
