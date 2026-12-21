<script lang="ts">
  import ChevronLeft from "@lucide/svelte/icons/chevron-left";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import type { Snippet } from "svelte";
  import type { GalleryFile } from "$lib/data/chatModels";
  import type { CconnectBlock, GalleryItem, SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { layout } from "$lib/platform/layout.svelte";
  import { awaitSharedFile } from "$lib/services/sharedArrival.svelte";
  import InstallCards from "$lib/screens/install/InstallCards.svelte";
  import PdfView from "$lib/screens/shared/PdfView.svelte";
  import AudioCard from "./AudioCard.svelte";
  import DrawingBlock from "./DrawingBlock.svelte";
  import MarkdownImage from "./MarkdownImage.svelte";
  import PageFrame from "./PageFrame.svelte";
  import ExpandButton from "./ExpandButton.svelte";
  import { documentFrame, MEDIA_FRAME_CLASS, pictureFrame, upTo } from "./mediaFrame";
  import { ROUND_ARROW_CLASS, ROUND_ICON_SIZE } from "./roundButton";
  import SuggestionChips from "./SuggestionChips.svelte";

  interface Props {
    data: CconnectBlock;
    onOpen: (url: string, filename: string, gallery?: GalleryFile[]) => void;
    compact?: boolean;
    onSuggest?: SuggestionPicker | null;
  }

  const { data, onOpen, compact = false, onSuggest = null }: Props = $props();

  const DRAWING_SIZE = $derived(`calc(var(--spacing) * ${compact ? 48 : 96})`);
  const ARROW_CLASS = `${ROUND_ARROW_CLASS} pointer-events-auto`;
  const PEEK = "2.5rem";

  const sheet = $derived(documentFrame(compact));
  const slideWidth = $derived(pictureFrame(compact).width);
  const railWidth = $derived(upTo(`calc(${slideWidth} + ${PEEK} * 2)`));

  const fileName = (url: string) => {
    const clean = url.split(/[?#]/)[0];
    return decodeURIComponent(clean.slice(clean.lastIndexOf("/") + 1)) || clean;
  };

  const openInGallery = $derived.by(() => {
    if (data.type !== "gallery" || data.items.length < 2) return onOpen;
    const gallery = data.items.map((item) => ({ url: item.url, name: fileName(item.url), poster: item.poster }));
    return (url: string, filename: string) => onOpen(url, filename, gallery);
  });

  let track = $state<HTMLDivElement | null>(null);
  let page = $state(0);
  let pdfFailed = $state<"missing" | "broken" | null>(null);

  $effect(() => {
    if (data.type !== "pdf" || pdfFailed !== "missing") return;
    return awaitSharedFile(data.url, () => (pdfFailed = null));
  });

  const goto = (index: number) => {
    const child = track?.children[index] as HTMLElement | undefined;
    child?.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
  };

  const syncPage = () => {
    if (!track) return;
    const center = track.scrollLeft + track.clientWidth / 2;
    let best = 0;
    let closest = Number.POSITIVE_INFINITY;
    for (const [index, child] of [...track.children].entries()) {
      const el = child as HTMLElement;
      const distance = Math.abs(el.offsetLeft + el.offsetWidth / 2 - center);
      if (distance < closest) {
        closest = distance;
        best = index;
      }
    }
    page = best;
  };
</script>

{#snippet framed(url: string, title: string | undefined, view: Snippet)}
  <div class="flex w-full justify-center select-none">
    <div data-shared={url} class="relative" style="width: {upTo(sheet.width)}">
      <div class="flex w-full overflow-hidden {MEDIA_FRAME_CLASS} bg-card" style="height: {sheet.height}">
        {@render view()}
      </div>
      <ExpandButton label={title ?? fileName(url)} onclick={() => onOpen(url, fileName(url))} />
    </div>
  </div>
{/snippet}

{#snippet media(item: GalleryItem, framed: boolean)}
  <MarkdownImage url={item.url} alt={item.alt ?? ""} poster={item.poster} waiting={item.waiting} onOpen={openInGallery} {compact} {framed} />
{/snippet}

{#if data.type === "gallery"}
  {#if data.items.length === 1}
    <div class="flex w-full justify-center select-none">{@render media(data.items[0], false)}</div>
  {:else}
    <div class="flex w-full flex-col items-center gap-2 select-none">
      <div class="relative flex items-center" style="width: {railWidth}">
        <div
          bind:this={track}
          onscroll={syncPage}
          class="no-scrollbar flex w-full snap-x snap-mandatory gap-1.5 overflow-x-auto scroll-smooth"
          style="padding-left: {PEEK}; padding-right: {PEEK};"
        >
          {#each data.items as item, index (index)}
            <div
              class="flex shrink-0 snap-center justify-center"
              style="width: {upTo(slideWidth)}"
            >
              {@render media(item, true)}
            </div>
          {/each}
        </div>
        <div class="pointer-events-none absolute inset-0 flex items-center justify-between">
          <button
            type="button"
            class={ARROW_CLASS}
            disabled={page === 0}
            aria-label="previous"
            onclick={() => goto(page - 1)}
          >
            <ChevronLeft size={ROUND_ICON_SIZE} />
          </button>
          <button
            type="button"
            class={ARROW_CLASS}
            disabled={page >= data.items.length - 1}
            aria-label="next"
            onclick={() => goto(page + 1)}
          >
            <ChevronRight size={ROUND_ICON_SIZE} />
          </button>
        </div>
      </div>
      <div class="flex h-2 items-center gap-1.5">
        {#each data.items as _item, index (index)}
          <button
            type="button"
            aria-label={`${index + 1}`}
            onclick={() => goto(index)}
            class="cursor-pointer rounded-full transition-all {index === page
              ? 'size-2 bg-accent'
              : 'size-1.5 bg-accent/30'}"
          ></button>
        {/each}
      </div>
    </div>
  {/if}
{:else if data.type === "playlist"}
  <div class="flex w-full justify-center">
    <AudioCard tracks={data.items.map((item) => ({ ...item, name: fileName(item.url) }))} {onOpen} {compact} />
  </div>
{:else if data.type === "suggestions"}
  <SuggestionChips items={data.items} onSelect={onSuggest} />
{:else if data.type === "install"}
  <InstallCards items={data.items} />
{:else if data.type === "drawing"}
  <DrawingBlock svg={data.svg} size={DRAWING_SIZE} />
{:else if data.type === "pdf"}
  {#if pdfFailed}
    <a
      href={data.url}
      target="_blank"
      rel="noreferrer"
      class="text-accent underline"
    >
      {data.title ?? fileName(data.url)}
    </a>
  {:else}
    {#snippet view()}
      <PdfView
        url={data.url}
        zoomable={!layout.mobile}
        onerror={(missing) => (pdfFailed = missing ? "missing" : "broken")}
      />
    {/snippet}
    {@render framed(data.url, data.title, view)}
  {/if}
{:else}
  {#snippet view()}
    <PageFrame
      url={data.url}
      name={fileName(data.url)}
      title={data.title ?? fileName(data.url)}
      class="size-full"
    />
  {/snippet}
  {@render framed(data.url, data.title, view)}
{/if}
