<script module lang="ts">
  import type { PreviewKind } from "$lib/data/previewKind";

  export const GALLERY_KINDS: PreviewKind[] = ["image", "video", "audio"];
</script>

<script lang="ts">
  import type { PreviewRequest } from "$lib/app/navigation.svelte";
  import { previewKindOf } from "$lib/data/previewKind";
  import { fallbackOf, revised, withoutFallback } from "$lib/data/url";
  import { devicePixels, sizedImage } from "$lib/services/imageSize";
  import { imageSrc, type FileFailure } from "$lib/services/mediaSource";
  import { videoStillOf } from "$lib/services/sharedApi";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import AudioStage from "$lib/ui/AudioStage.svelte";
  import MediaPlayer from "$lib/ui/MediaPlayer.svelte";
  import ZoomPane from "$lib/ui/ZoomPane.svelte";
  import UnshownFile from "./UnshownFile.svelte";

  interface Props {
    item: PreviewRequest;
    active: boolean;
    revision: number;
    autoplay?: boolean;
    onEnded?: () => void;
    onPrevious?: (() => void) | null;
    onNext?: (() => void) | null;
    onmenu?: (event: MouseEvent) => void;
  }

  const { item, active, revision, autoplay = false, onEnded, onPrevious = null, onNext = null, onmenu }: Props = $props();

  const kind = $derived(item.kind ?? previewKindOf(item.name));
  const base = $derived(withoutFallback(item.url));
  const source = $derived(revised(base, revision));
  const fallback = $derived(fallbackOf(item.url));

  let height = $state(0);
  let loadedFor = $state<string | null>(null);
  let failed = $state.raw<{ source: string; failure: FileFailure } | null>(null);

  const loaded = $derived(loadedFor === source);
  const failure = $derived(failed?.source === source ? failed.failure : null);
  const fail = (reason: FileFailure = "damaged") => (failed = { source, failure: reason });
  const served = $derived(item.poster ? null : videoStillOf(base));
  const frame = $derived(
    item.poster ?? (served && height ? sizedImage(served, devicePixels(height)) : null),
  );
</script>

<div bind:clientHeight={height} class="relative flex min-h-0 flex-1 flex-col">
  {#if failure}
    <UnshownFile url={base} filename={item.name} {failure} class="flex-1" />
  {:else if kind === "image"}
    <ZoomPane class="min-h-0 flex-1" {active}>
      <img
        {@attach imageSrc(() => ({
          url: source,
          fallback,
          onload: () => (loadedFor = source),
          onerror: fail,
        }))}
        alt={item.name}
        draggable="false"
        oncontextmenu={onmenu}
        class="h-full w-full object-contain"
      />
      {#if !loaded}
        <CenteredProgress class="absolute inset-0" />
      {/if}
    </ZoomPane>
  {:else if kind === "video" && active}
    <MediaPlayer
      url={source}
      kind="video"
      title={item.name}
      onprevious={onPrevious}
      onnext={onNext}
      poster={frame}
      zoomable
      onerror={fail}
      class="min-h-0 flex-1"
    />
  {:else if kind === "video"}
    <div class="flex min-h-0 flex-1 items-center justify-center">
      {#if frame}
        <img {@attach imageSrc(() => ({ url: frame }))} alt="" draggable="false" class="h-full w-full object-contain" />
      {/if}
    </div>
  {:else if kind === "audio"}
    <AudioStage
      url={source}
      {base}
      filename={item.name}
      {active}
      {autoplay}
      onerror={fail}
      onended={onEnded}
      onprevious={onPrevious}
      onnext={onNext}
    />
  {:else}
    <EmptyState icon={fileIcon(item.name)} text={item.name} class="flex-1" />
  {/if}
</div>
