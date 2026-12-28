<script lang="ts">
  import ChevronUp from "@lucide/svelte/icons/chevron-up";
  import Download from "@lucide/svelte/icons/download";
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import { formatSize, linkedFileName } from "$lib/data/format";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { hostOf } from "$lib/screens/browser/browserZoom";
  import { changeInPlace } from "$lib/screens/chat/blocks/stickyHeads";
  import { relativeFromUrl, type SharedEntry } from "$lib/services/sharedApi";
  import { readSharedFile } from "$lib/services/sharedArrival.svelte";
  import { downloadShared, type SharedItem } from "$lib/services/sharedFiles";
  import { PILL_BUTTON_CLASS, PILL_GLYPH_CLASS } from "./chatPill";
  import { middleEllipsis } from "./ellipsis";
  import ExtensionTag, { TAG_CORNER_CLASS } from "./ExtensionTag.svelte";
  import FileThumb from "./FileThumb.svelte";
  import FoldGrid from "./FoldGrid.svelte";
  import { gridHeight } from "./gridHeight";
  import { FRAME_ASPECT, MEDIA_FRAME_CLASS } from "./mediaFrame";
  import { menuPointOf, type SharedMenuHandler } from "./menuSurface";
  import { ROW_MENU_TRIGGER_CLASS, rowMenuReveal } from "./RowMenu.svelte";
  import SaveFilesButtons from "./SaveFilesButtons.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    urls: string[];
    onOpen: (url: string, filename: string) => void;
    onMenu?: SharedMenuHandler | null;
  }

  const { urls, onOpen, onMenu = null }: Props = $props();

  const CARD_WIDTH = 160;
  const CARD_GAP = 6;
  const ROWS = 2;
  const CARD_CLASS = `${MEDIA_FRAME_CLASS} bg-card`;

  const listed = $derived(urls.join("\n"));
  const files = $derived<SharedItem[]>([...new Set(listed.split("\n"))].map((url) => ({ url, name: linkedFileName(url) })));

  const entries = $state<Record<string, SharedEntry | null>>({});
  let block = $state<HTMLDivElement | null>(null);

  const there = $derived(files.filter(({ url }) => entries[url] !== null));
  const total = $derived(
    files.every(({ url }) => url in entries) ? there.reduce((sum, { url }) => sum + (entries[url]?.size ?? 0), 0) : null,
  );

  $effect(() => {
    const stops = files.map(({ url }) => readSharedFile(url, (entry) => (entries[url] = entry)));
    return () => stops.forEach((stop) => stop());
  });

  const inPlace = changeInPlace();

  const fold = (toggle: () => void) => {
    if (inPlace && block) void inPlace(block, toggle);
    else toggle();
  };
</script>

{#snippet card(file: SharedItem)}
  {const entry = $derived(entries[file.url])}
  {const gone = $derived(entry === null)}
  {const shared = $derived(relativeFromUrl(file.url) !== null)}
  <div data-shared={file.url} class="group relative flex flex-col overflow-hidden {CARD_CLASS}">
    <div class="relative w-full shrink-0 overflow-hidden {gone ? 'opacity-40' : ''}" style:aspect-ratio={FRAME_ASPECT}>
      <FileThumb url={file.url} name={file.name} class="size-full" />
      <ExtensionTag name={file.name} class={TAG_CORNER_CLASS} />
    </div>
    <div class="flex h-11 items-center pr-1 pl-3">
      <div class="min-w-0 flex-1">
        <p {@attach middleEllipsis(file.name)} class="truncate text-body-sm"></p>
        <p class="h-4 truncate text-caption text-on-surface-variant">
          {gone ? t("FILE_UNAVAILABLE") : entry ? formatSize(entry.size) : shared ? "" : hostOf(file.url)}
        </p>
      </div>
      {#if !gone}
        <TooltipIconButton label={t("SAVE")} class="z-10" onclick={() => void downloadShared(file.url, file.name)}>
          <Download />
        </TooltipIconButton>
      {/if}
    </div>
    <button
      type="button"
      title={file.name}
      aria-label={file.name}
      onclick={() => onOpen(file.url, file.name)}
      class="absolute inset-0 cursor-pointer rounded-panel"
    ></button>
    {#if onMenu && shared}
      <div class="absolute top-2 right-2 z-10 flex rounded-full bg-surface-variant {rowMenuReveal(false)}">
        <button
          type="button"
          aria-label={t("MORE_OPTIONS")}
          aria-haspopup="menu"
          onclick={(event) => onMenu(file.url, file.name, menuPointOf(event))}
          class={ROW_MENU_TRIGGER_CLASS}
        >
          <EllipsisVertical size={16} />
        </button>
      </div>
    {/if}
  </div>
{/snippet}

{#snippet more(expanded: boolean, hidden: number, toggle: () => void)}
  <button
    type="button"
    aria-expanded={expanded}
    onclick={() => fold(toggle)}
    class={expanded
      ? `${PILL_BUTTON_CLASS} col-span-full justify-self-center`
      : `${CARD_CLASS} flex cursor-pointer flex-col items-center justify-center text-body-sm text-on-surface-variant hover:text-on-surface`}
  >
    {#if expanded}
      <ChevronUp class={PILL_GLYPH_CLASS} />
      {t("SHOW_LESS")}
    {:else}
      <span class="text-headline text-on-surface">+{hidden}</span>
      {t("SHOW_MORE")}
    {/if}
  </button>
{/snippet}

{#snippet foot()}
  {#if files.length > 1}
    <div class="col-span-full mt-1 flex items-center gap-2">
      <div class="min-w-0 flex-1">
        <p class="truncate text-body-sm">{plural("FILE_COUNT", files.length)}</p>
        <p class="h-4 truncate text-caption text-on-surface-variant">{total ? formatSize(total) : ""}</p>
      </div>
      {#if there.length}
        <SaveFilesButtons files={there} />
      {/if}
    </div>
  {/if}
{/snippet}

<div bind:this={block} {@attach gridHeight} class="w-full select-none">
  <FoldGrid items={files} keyOf={(file) => file.url} cell={CARD_WIDTH} gap={CARD_GAP} rows={ROWS} centered item={card} {more} {foot} />
</div>
