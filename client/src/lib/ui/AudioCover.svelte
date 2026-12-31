<script lang="ts">
  import Music from "@lucide/svelte/icons/music";
  import { devicePixels, sizedImage } from "$lib/services/imageSize";
  import { imageSrc } from "$lib/services/mediaSource";
  import { audioCoverOf } from "$lib/services/sharedApi";
  import { NO_PICTURE_CLASS } from "./mediaFrame";

  interface Props {
    url: string;
    cover?: boolean | null;
    class?: string;
  }

  const { url, cover = true, class: className = "" }: Props = $props();

  let box = $state.raw<DOMRectReadOnly>();
  let loadedFor = $state<string | null>(null);
  let failedFor = $state<string | null>(null);

  const side = $derived(Math.round(box?.width ?? 0));
  const served = $derived(cover === null ? undefined : cover ? audioCoverOf(url) : null);
  const source = $derived(served && side ? sizedImage(served, devicePixels(side)) : null);
  const missing = $derived(served === null || (source !== null && failedFor === source));
</script>

<div bind:contentRect={box} class="relative aspect-square overflow-hidden {className}">
  {#if missing}
    <div class={NO_PICTURE_CLASS}>
      <Music class="[&>circle]:fill-current" />
    </div>
  {:else if source}
    {#key source}
      <img
        {@attach imageSrc(() => ({ url: source, onload: () => (loadedFor = source), onerror: () => (failedFor = source) }))}
        alt=""
        draggable="false"
        class="size-full object-cover {loadedFor === source ? '' : 'invisible'}"
      />
    {/key}
  {/if}
</div>
