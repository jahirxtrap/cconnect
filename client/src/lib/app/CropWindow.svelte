<script lang="ts">
  import { afterPaint } from "$lib/platform/afterPaint";
  import { cropFinish, cropReady, cropSource } from "$lib/platform/screenCapture.svelte";
  import ScreenCropper from "./ScreenCropper.svelte";

  let source = $state<string | null>(null);

  const show = async () => {
    const url = await cropSource();
    const image = new Image();
    image.src = url;
    await image.decode();
    source = url;
    afterPaint(() => void cropReady());
  };

  void show();
</script>

{#if source}
  <ScreenCropper {source} onPick={(area) => void cropFinish(area)} />
{/if}
