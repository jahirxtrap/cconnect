<script lang="ts">
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { previewKindOf } from "$lib/data/previewKind";
  import { devicePixels, sizedImage } from "$lib/services/imageSize";
  import { imageSrc, servedSrc } from "$lib/services/mediaSource";
  import { videoStillOf } from "$lib/services/sharedApi";
  import AudioCover from "./AudioCover.svelte";
  import CachedIcon from "./CachedIcon.svelte";
  import { fileIcon } from "./fileIcons";
  import { NO_PICTURE_CLASS } from "./mediaFrame";
  import { nearView } from "./nearView";

  interface Props {
    url: string;
    name: string;
    poster?: string | null;
    class?: string;
  }

  const { url, name, poster, class: className = "" }: Props = $props();

  let box = $state.raw<DOMRectReadOnly>();
  let near = $state(false);
  let stillMissing = $state(false);
  let failed = $state(false);

  const side = $derived(Math.round(box?.width ?? 0));
  const kind = $derived(previewKindOf(name));
  const drawn = $derived(kind === "image" || kind === "pdf");
  const still = $derived(
    drawn ? url : stillMissing ? null : (poster ?? (kind === "video" ? videoStillOf(url) : null)),
  );
  const ready = $derived(near && side > 0);
  const pictured = $derived(kind === "audio" || kind === "video" || !!still);

  $effect(() => serverSettings.ensure());
</script>

<div {@attach nearView(() => (near = true))} bind:contentRect={box} class="relative overflow-hidden {className}">
  {#if ready}
    {#if kind === "audio"}
      <AudioCover {url} class="size-full" />
    {:else if still}
      <img
        {@attach imageSrc(() => ({
          url: sizedImage(still, devicePixels(side)),
          borrow: true,
          onload: () => (failed = false),
          onerror: () => {
            if (drawn) failed = true;
            else stillMissing = true;
          },
        }))}
        alt=""
        draggable="false"
        class="size-full object-cover {kind === 'pdf' ? 'object-top' : ''} {failed ? 'invisible' : ''}"
      />
    {:else if kind === "video" && still === null}
      <video
        {@attach servedSrc(() => ({ url, onload: () => (failed = false), onerror: () => (failed = true) }))}
        onerror={() => (failed = true)}
        preload="metadata"
        muted
        class="size-full object-cover {failed ? 'invisible' : ''}"
      ></video>
    {/if}
  {/if}
  {#if failed || !pictured}
    <div class="absolute inset-0 {NO_PICTURE_CLASS}">
      <CachedIcon icon={fileIcon(name)} />
    </div>
  {/if}
</div>
