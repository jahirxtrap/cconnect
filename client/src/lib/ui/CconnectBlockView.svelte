<script lang="ts">
  import ChevronLeft from "@lucide/svelte/icons/chevron-left";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import type { Snippet } from "svelte";
  import { mediaKindOf, type GalleryFile } from "$lib/data/chatModels";
  import { extensionOf } from "$lib/data/paths";
  import { isOffice, previewKindOf } from "$lib/data/previewKind";
  import { revised } from "$lib/data/url";
  import type { CconnectBlock, GalleryItem, SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { layout } from "$lib/platform/layout.svelte";
  import { awaitSharedFile, followSharedFile } from "$lib/services/sharedArrival.svelte";
  import InstallCards from "$lib/screens/install/InstallCards.svelte";
  import BookView from "$lib/screens/shared/BookView.svelte";
  import { DocumentTools } from "$lib/screens/shared/documentTools.svelte";
  import OfficeView from "$lib/screens/shared/OfficeView.svelte";
  import PdfView from "$lib/screens/shared/PdfView.svelte";
  import UnshownFile from "$lib/screens/shared/UnshownFile.svelte";
  import AudioCard from "./AudioCard.svelte";
  import CenteredProgress from "./CenteredProgress.svelte";
  import DrawingBlock from "./DrawingBlock.svelte";
  import ExtensionTag, { TAG_CORNER_CLASS } from "./ExtensionTag.svelte";
  import MarkdownImage from "./MarkdownImage.svelte";
  import PageFrame from "./PageFrame.svelte";
  import ExpandButton from "./ExpandButton.svelte";
  import FileCards from "./FileCards.svelte";
  import { documentFrame, MEDIA_FRAME_CLASS, pictureFrame, upTo } from "./mediaFrame";
  import type { SharedMenuHandler } from "./menuSurface";
  import { nearView } from "./nearView";
  import { ROUND_ARROW_CLASS, ROUND_ICON_SIZE } from "./roundButton";
  import SuggestionChips from "./SuggestionChips.svelte";

  interface Props {
    data: CconnectBlock;
    onOpen: (url: string, filename: string, gallery?: GalleryFile[]) => void;
    onMenu?: SharedMenuHandler | null;
    compact?: boolean;
    onSuggest?: SuggestionPicker | null;
  }

  const { data, onOpen, onMenu = null, compact = false, onSuggest = null }: Props = $props();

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

  const isMedia = (url: string) => mediaKindOf(previewKindOf(fileName(url))) !== null;

  const openInGallery = $derived.by(() => {
    const media: GalleryItem[] =
      data.type === "gallery" ? data.items : data.type === "files" ? data.items.filter(({ url }) => isMedia(url)) : [];
    if (media.length < 2) return onOpen;
    const gallery = media.map((item) => ({ url: item.url, name: fileName(item.url), poster: item.poster }));
    return (url: string, filename: string) =>
      onOpen(url, filename, gallery.some((file) => file.url === url) ? gallery : undefined);
  });

  let track = $state<HTMLDivElement | null>(null);
  let page = $state(0);
  let failed = $state<"missing" | "broken" | null>(null);
  let near = $state(false);
  let version = $state(0);

  const tools = new DocumentTools();
  const awaited = $derived(data.type === "pdf" || data.type === "document" ? data.url : null);
  const followed = $derived(awaited ?? (data.type === "html" ? data.url : null));
  const source = $derived(revised(followed ?? "", version));
  const documentKind = $derived(data.type === "document" ? previewKindOf(fileName(data.url)) : null);
  const drawable = $derived(data.type !== "document" || documentKind === "book" || isOffice(documentKind));

  $effect(() => {
    if (awaited === null || failed !== "missing") return;
    return awaitSharedFile(awaited, () => (failed = null));
  });

  $effect(() => {
    failed = null;
    if (followed === null) return;
    return followSharedFile(followed, () => {
      version++;
      failed = null;
    });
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
      {#if tools.sheets.length < 2}
        <ExtensionTag name={extensionOf(fileName(url)) ? fileName(url) : (title ?? "")} class={TAG_CORNER_CLASS} />
      {/if}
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
{:else if data.type === "files"}
  <FileCards urls={data.items.map((item) => item.url)} onOpen={openInGallery} {onMenu} />
{:else if !drawable && "url" in data}
  <FileCards urls={[data.url]} {onOpen} {onMenu} />
{:else if data.type === "suggestions"}
  <SuggestionChips items={data.items} onSelect={onSuggest} />
{:else if data.type === "install"}
  <InstallCards items={data.items} />
{:else if data.type === "drawing"}
  <DrawingBlock svg={data.svg} size={DRAWING_SIZE} />
{:else if failed}
  {const filename = $derived(fileName(data.url))}
  {#snippet view()}
    <UnshownFile url={data.url} {filename} detail={filename} class="flex-1" />
  {/snippet}
  {@render framed(data.url, data.title, view)}
{:else if data.type === "pdf"}
  {#snippet view()}
    <PdfView
      url={source}
      filename={fileName(data.url)}
      {tools}
      zoomable={!layout.mobile}
      inline
      onerror={(missing) => (failed = missing ? "missing" : "broken")}
    />
  {/snippet}
  {@render framed(data.url, data.title, view)}
{:else if data.type === "document"}
  {#snippet view()}
    <div {@attach nearView(() => (near = true))} class="flex min-w-0 flex-1 flex-col">
      {#if !near}
        <CenteredProgress class="flex-1" />
      {:else if documentKind && isOffice(documentKind)}
        <OfficeView
          url={source}
          filename={fileName(data.url)}
          kind={documentKind}
          {tools}
          inline
          onerror={() => (failed = "missing")}
        />
      {:else}
        <BookView
          url={source}
          base={data.url}
          filename={fileName(data.url)}
          {tools}
          remembered
          inline
          onerror={() => (failed = "missing")}
        />
      {/if}
    </div>
  {/snippet}
  {@render framed(data.url, data.title, view)}
{:else}
  {#snippet view()}
    <PageFrame
      url={source}
      name={fileName(data.url)}
      title={data.title ?? fileName(data.url)}
      class="size-full"
    />
  {/snippet}
  {@render framed(data.url, data.title, view)}
{/if}
