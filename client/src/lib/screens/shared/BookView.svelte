<script lang="ts">
  import ChevronLeft from "@lucide/svelte/icons/chevron-left";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import { untrack } from "svelte";
  import { isEditing } from "$lib/data/paneFocus.svelte";
  import { theme } from "$lib/design/theme.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { arrivesLater, fetchBlob } from "$lib/services/mediaSource";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import { pinchWheel } from "$lib/ui/pinchWheel";
  import { ROUND_ARROW_CLASS, ROUND_ICON_SIZE } from "$lib/ui/roundButton";
  import SelectDialog from "$lib/ui/SelectDialog.svelte";
  import Slider from "$lib/ui/Slider.svelte";
  import { ZOOM_NOTCH } from "$lib/ui/zoomLevels";
  import { openBook, type BookLook, type BookSpot, type OpenedBook, type PageTurn } from "./bookEngine";
  import { bookPlace, bookScale, keepBookPlace, keepBookScale } from "./bookMemory";
  import DocumentFind from "./DocumentFind.svelte";
  import type { DocumentTools } from "./documentTools.svelte";
  import UnshownFile from "./UnshownFile.svelte";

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
          if (!inline) {
            tools.place = next.page;
            tools.progress = next.page ? null : next.fraction;
          }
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
      if (!inline && made.chapters.length) tools.contents = () => (listing = true);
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
      tools.contents = null;
      tools.place = null;
      tools.progress = null;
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
  <div bind:this={host} {@attach pinchWheel} class="relative min-h-0 flex-1 overflow-hidden text-on-surface"></div>
  {#if tools.finding}
    <DocumentFind {tools} />
  {/if}
  {#if failed}
    <UnshownFile url={base} {filename} class="absolute inset-0" />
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
    <div class="flex shrink-0 items-center gap-2 p-(--page-inset)">
      <button type="button" aria-label={t("PREVIOUS_PAGE")} onclick={() => book?.turn("left")} class={ROUND_ARROW_CLASS}>
        <ChevronLeft size={ROUND_ICON_SIZE} />
      </button>
      <Slider
        value={spot?.fraction ?? 0}
        max={1}
        step={PROGRESS_STEP}
        showValue={false}
        onChange={(fraction) => book?.seek(fraction)}
        class="min-w-0 flex-1"
      />
      <button type="button" aria-label={t("NEXT_PAGE")} onclick={() => book?.turn("right")} class={ROUND_ARROW_CLASS}>
        <ChevronRight size={ROUND_ICON_SIZE} />
      </button>
    </div>
  {/if}
</div>

{#if listing && book}
  {const chapters = $derived(book.chapters)}
  <SelectDialog
    title={t("DOCUMENT_CONTENTS")}
    options={chapters.map(({ label, depth }, index) => ({ value: String(index), label, depth }))}
    selected={String(chapters.findIndex((chapter) => chapter.label === spot?.chapter))}
    onSelect={(index) => book?.goTo(chapters[Number(index)].href)}
    onDismiss={() => (listing = false)}
  />
{/if}
