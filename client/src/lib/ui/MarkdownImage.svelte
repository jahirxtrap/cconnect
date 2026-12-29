<script lang="ts">
  import ImageOff from "@lucide/svelte/icons/image-off";
  import { visibleName } from "$lib/data/format";
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { previewKindOf } from "$lib/data/previewKind";
  import type { Waiting } from "$lib/markdown/cconnectBlock";
  import { backend, servedBy } from "$lib/services/backend.svelte";
  import { devicePixels, sizedImage } from "$lib/services/imageSize";
  import { imageSrc } from "$lib/services/mediaSource";
  import { fittedImageOf, videoStillOf } from "$lib/services/sharedApi";
  import AudioCard from "./AudioCard.svelte";
  import AudioStage from "./AudioStage.svelte";
  import CenteredProgress from "./CenteredProgress.svelte";
  import ExpandButton from "./ExpandButton.svelte";
  import ExtensionTag, { TAG_CORNER_CLASS } from "./ExtensionTag.svelte";
  import ExternalLinkDialog from "./ExternalLinkDialog.svelte";
  import { chosen, OWN_LINKS } from "./linkOwner";
  import { FRAME_ASPECT, MEDIA_FRAME_CLASS, pictureFrame } from "./mediaFrame";
  import MediaPlayer from "./MediaPlayer.svelte";
  import { nearView } from "./nearView";
  import { openWebLink, WEB_LINK } from "./webLink";

  interface Props {
    url: string;
    alt: string;
    name?: string;
    poster?: string;
    onOpen: (url: string, filename: string) => void;
    compact?: boolean;
    framed?: boolean;
    waiting?: Waiting;
  }

  const { url, alt, name, poster, onOpen, compact = false, framed = false, waiting }: Props = $props();

  let status = $state<"loading" | "ready" | "error">("loading");
  let player = $state<MediaPlayer | null>(null);
  let stage = $state<AudioStage | null>(null);
  let near = $state(false);

  const resolved = $derived(url);

  const filename = $derived.by(() => {
    const raw = resolved.split(/[?#]/)[0].split("/").pop() ?? "";
    try {
      return visibleName(decodeURIComponent(raw) || "image");
    } catch {
      return visibleName(raw) || "image";
    }
  });

  const kind = $derived(previewKindOf(filename));
  const video = $derived(kind === "video");
  const audio = $derived(kind === "audio");
  const picture = $derived(!video && !audio);
  const outside = $derived(!servedBy(resolved, backend.profileOf(resolved)));
  const page = $derived(WEB_LINK.test(resolved) && (kind === "html" || (status === "error" && kind === "text" && outside)));

  let asked = $state<string | null>(null);

  const follow = (event: MouseEvent) => {
    event.preventDefault();
    if (outside) openWebLink(resolved, chosen(event.currentTarget as Element), (link) => (asked = link));
    else onOpen(resolved, filename);
  };

  let frameHeight = $state(0);
  let stillMissing = $state(false);

  const served = $derived(poster || !video ? null : videoStillOf(resolved));
  const still = $derived(
    stillMissing
      ? undefined
      : poster || (served ? sizedImage(served, devicePixels(frameHeight)) : undefined),
  );
  const shownUrl = $derived(
    !picture || !frameHeight ? undefined : fittedImageOf(resolved, devicePixels(frameHeight * FRAME_ASPECT)),
  );

  $effect(() => {
    serverSettings.ensure();
  });
</script>

{#if audio && !framed}
  <AudioCard tracks={[{ url: resolved, name: filename, title: alt }]} {onOpen} {compact} />
{:else if page}
  <span {...OWN_LINKS} class="mr-auto min-w-0 wrap-anywhere">
    <a href={resolved} onclick={follow} class="inline-link">{alt || (outside ? resolved : filename)}</a>
  </span>
  {#if asked}
    <ExternalLinkDialog url={asked} onDismiss={() => (asked = null)} />
  {/if}
{:else}
  <div
    {@attach nearView(() => (near = true))}
    bind:clientHeight={frameHeight}
    data-shared={waiting ? undefined : resolved}
    class="relative flex max-w-full shrink items-center justify-center overflow-hidden {MEDIA_FRAME_CLASS} bg-card select-none"
    style:height={pictureFrame(compact).height}
    style:aspect-ratio={FRAME_ASPECT}
  >
    {#if video || audio}
      {#if audio}
        {#if near}
          <AudioStage bind:this={stage} url={resolved} base={resolved} {filename} title={alt || undefined} mini />
        {/if}
      {:else if near && frameHeight && served !== undefined}
        {#key stillMissing}
          <MediaPlayer
            bind:this={player}
            url={resolved}
            kind="video"
            title={alt || filename}
            poster={still}
            tag={filename}
            onPosterError={() => (stillMissing ||= still !== undefined)}
            preload={still ? "none" : undefined}
            class="size-full"
          />
        {/key}
      {/if}
      <ExpandButton
        label={filename}
        onclick={() => {
          player?.handOff();
          stage?.handOff();
          onOpen(resolved, filename);
        }}
      />
    {:else if status === "error"}
      <button
        type="button"
        onclick={() => onOpen(resolved, filename)}
        data-shared={resolved}
        class="flex size-full cursor-pointer flex-col items-center justify-center gap-2 p-3 text-on-surface-variant"
      >
        <ImageOff size={18} class="shrink-0" />
        <span class="line-clamp-2 text-center text-body-sm">{alt || resolved}</span>
      </button>
    {:else if status === "loading" && near}
      <CenteredProgress class="pointer-events-none absolute inset-0" />
    {/if}
    {#if waiting}
      <span role="status" aria-label={waiting.text} class="absolute right-3 bottom-(--chat-pad-md) text-caption text-faint tabular-nums">
        {waiting.elapsed || ""}
      </span>
    {:else if picture}
      <button
        type="button"
        onclick={() => onOpen(resolved, filename)}
        data-shared={resolved}
        aria-label={alt || filename}
        class="flex size-full cursor-pointer items-center justify-center {status === 'error' ? 'hidden' : ''}"
      >
        {#if near && shownUrl}
          <img
            {@attach imageSrc(() => ({
              url: shownUrl,
              onload: () => (status = "ready"),
              onerror: () => (status = "error"),
            }))}
            alt={alt || ""}
            draggable="false"
            class="max-h-full max-w-full object-contain"
          />
        {/if}
      </button>
      {#if status === "ready"}
        <ExtensionTag name={name ?? filename} class={TAG_CORNER_CLASS} />
      {/if}
    {/if}
  </div>
{/if}
