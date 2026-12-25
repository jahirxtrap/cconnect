<script lang="ts">
  import ChevronLeft from "@lucide/svelte/icons/chevron-left";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import TableOfContents from "@lucide/svelte/icons/table-of-contents";
  import { untrack } from "svelte";
  import { formatPercent } from "$lib/data/format";
  import { isEditing } from "$lib/data/paneFocus.svelte";
  import { theme } from "$lib/design/theme.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { arrivesLater, fetchBlob } from "$lib/services/mediaSource";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import CompactDialog, { DIALOG_LIST_CLASS } from "$lib/ui/CompactDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import ListRow from "$lib/ui/ListRow.svelte";
  import { pinchWheel } from "$lib/ui/pinchWheel";
  import { ROUND_ARROW_CLASS, ROUND_ICON_SIZE } from "$lib/ui/roundButton";
  import Slider from "$lib/ui/Slider.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { ZOOM_NOTCH } from "$lib/ui/zoomLevels";
  import { openBook, type BookLook, type BookSpot, type OpenedBook, type PageTurn } from "./bookEngine";
  import { bookPlace, bookScale, keepBookPlace, keepBookScale } from "./bookMemory";
  import DocumentFind from "./DocumentFind.svelte";
  import type { DocumentTools } from "./documentTools.svelte";

  interface Props {
    url: string;
    base: string;
    filename: string;
    tools: DocumentTools;
    remembered: boolean;
    inline?: boolean;
    onerror: () => void;
  }

  const { url, base, filename, tools, remembered, inline = false, onerror }: Props = $props();

  const PROGRESS_STEP = 0.001;
  const CHAPTER_INDENT = 16;
  const ARROW_CLASS = `${ROUND_ARROW_CLASS} pointer-events-auto`;
  const TURNS: Record<string, PageTurn> = {
    ArrowLeft: "left",
    ArrowRight: "right",
    PageUp: "previous",
    PageDown: "next",
    " ": "next",
  };

  let frame = $state<HTMLDivElement | null>(null);
  let host = $state<HTMLDivElement | null>(null);
  let book = $state.raw<OpenedBook | null>(null);
  let spot = $state.raw<BookSpot | null>(null);
  let failed = $state(false);
  let listing = $state(false);
  let wheeled = 0;

  const lookNow = (node: HTMLElement): BookLook => {
    const style = getComputedStyle(node);
    return {
      dark: theme.kind === "dark",
      scheme: style.colorScheme,
      ink: style.color,
      link: style.getPropertyValue("--c-accent"),
    };
  };

  const onkey = (event: KeyboardEvent) => {
    const { key, code, ctrlKey, metaKey, shiftKey, altKey } = event;
    const passed = new KeyboardEvent("keydown", {
      key,
      code,
      ctrlKey,
      metaKey,
      shiftKey,
      altKey,
      bubbles: true,
      cancelable: true,
    });
    if (!host?.dispatchEvent(passed)) event.preventDefault();
  };

  const onKeydown = (event: KeyboardEvent) => {
    const way = event.ctrlKey || event.metaKey || event.altKey || isEditing() ? undefined : TURNS[event.key];
    if (!way || !book) return;
    event.preventDefault();
    event.stopPropagation();
    book.turn(way);
  };

  const onWheel = (event: WheelEvent) => {
    if (inline && !event.ctrlKey) return;
    event.preventDefault();
    wheeled += Math.abs(event.deltaY) > Math.abs(event.deltaX) ? event.deltaY : event.deltaX;
    if (Math.abs(wheeled) < (event.ctrlKey ? ZOOM_NOTCH / 2 : ZOOM_NOTCH)) return;
    if (event.ctrlKey) tools.zoom(wheeled < 0 ? 1 : -1);
    else book?.turn(wheeled < 0 ? "previous" : "next");
    wheeled = 0;
  };

  $effect(() => {
    const box = host;
    const source = url;
    if (!box) return;
    let cancelled = false;
    let opened: OpenedBook | null = null;
    let detach: (() => void) | null = null;
    failed = false;

    const open = async () => {
      const file = new File([await fetchBlob(source)], filename);
      if (cancelled) return;
      const made = await openBook(box, file, {
        place: spot?.cfi ?? (remembered ? bookPlace(base) : null),
        scale: bookScale(),
        look: lookNow(box),
        onkey,
        onscale: (scale) => {
          tools.scale = scale;
          keepBookScale(scale);
        },
        onmove: (next) => {
          if (cancelled) return;
          spot = next;
          if (remembered) keepBookPlace(base, next.cfi);
        },
      });
      if (cancelled) {
        made.close();
        return;
      }
      opened = made;
      book = made;
      detach = tools.attach(made);
      if (!inline && document.activeElement === document.body) frame?.focus({ preventScroll: true });
    };

    untrack(() =>
      open().catch((error: unknown) => {
        if (cancelled) return;
        if (arrivesLater(error)) onerror();
        else failed = true;
      }),
    );

    return () => {
      cancelled = true;
      detach?.();
      opened?.close();
      book = null;
    };
  });

  $effect(() => {
    const box = host;
    void theme.kind;
    if (box) book?.dress(lookNow(box));
  });
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
<div
  bind:this={frame}
  role="document"
  tabindex="-1"
  onkeydown={onKeydown}
  onwheel={onWheel}
  class="relative flex min-h-0 flex-1 flex-col outline-none"
>
  <div bind:this={host} use:pinchWheel class="relative min-h-0 flex-1 overflow-hidden text-on-surface"></div>
  {#if tools.finding}
    <DocumentFind {tools} />
  {/if}
  {#if failed}
    <EmptyState icon={fileIcon(filename)} text={t("DOCUMENT_UNSUPPORTED")} class="absolute inset-0" />
  {:else if !book}
    <CenteredProgress class="absolute inset-0" />
  {:else if inline}
    <div class="pointer-events-none absolute inset-x-2 inset-y-0 flex items-center justify-between">
      <button type="button" aria-label={t("PREVIOUS_PAGE")} onclick={() => book?.turn("left")} class={ARROW_CLASS}>
        <ChevronLeft size={ROUND_ICON_SIZE} />
      </button>
      <button type="button" aria-label={t("NEXT_PAGE")} onclick={() => book?.turn("right")} class={ARROW_CLASS}>
        <ChevronRight size={ROUND_ICON_SIZE} />
      </button>
    </div>
  {:else}
    <div class="flex shrink-0 items-center gap-1 px-2 pb-1">
      {#if book.chapters.length}
        <TooltipIconButton label={t("BOOK_CONTENTS")} onclick={() => (listing = true)}>
          <TableOfContents />
        </TooltipIconButton>
      {/if}
      <TooltipIconButton label={t("PREVIOUS_PAGE")} onclick={() => book?.turn("left")}>
        <ChevronLeft />
      </TooltipIconButton>
      <div class="flex min-w-0 flex-1 flex-col">
        {#if book.chapters.length}
          <p class="min-h-lh truncate text-center text-caption text-on-surface-variant">{spot?.chapter}</p>
        {/if}
        <Slider
          value={spot?.fraction ?? 0}
          max={1}
          step={PROGRESS_STEP}
          showValue={false}
          onChange={(fraction) => book?.seek(fraction)}
        />
      </div>
      <span class="min-w-[4ch] shrink-0 text-right text-caption text-faint tabular-nums">
        {formatPercent(spot?.fraction ?? 0)}
      </span>
      <TooltipIconButton label={t("NEXT_PAGE")} onclick={() => book?.turn("right")}>
        <ChevronRight />
      </TooltipIconButton>
    </div>
  {/if}
</div>

{#if listing && book}
  <CompactDialog title={t("BOOK_CONTENTS")} onDismiss={() => (listing = false)}>
    <div class={DIALOG_LIST_CLASS}>
      {#each book.chapters as chapter, index (index)}
        <div style:padding-left="{chapter.depth * CHAPTER_INDENT}px">
          <ListRow
            title={chapter.label}
            class={chapter.label === spot?.chapter ? "text-accent" : ""}
            onclick={() => {
              listing = false;
              book?.goTo(chapter.href);
            }}
          />
        </div>
      {/each}
    </div>
  </CompactDialog>
{/if}
