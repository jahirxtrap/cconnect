<script lang="ts">
  import ChevronsDown from "@lucide/svelte/icons/chevrons-down";
  import { tick, untrack, type Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { keepFocus } from "$lib/ui/keepFocus";
  import { dockArea } from "$lib/ui/dockArea.svelte";
  import { LOAD_MORE_PX } from "$lib/ui/paging";
  import { scrollbarWidth } from "$lib/ui/scrollbar";
  import { ScrollPlace } from "$lib/ui/scrollPlace";
  import { firstSpot, middleRow, topOf, type ChatSpot } from "./chatSpot";
  import { provideChangeInPlace, provideColumnShift, provideStickyHeads } from "./blocks/stickyHeads";

  interface Props {
    follow?: boolean;
    asked?: number | null;
    hasContent?: boolean;
    bottomInset?: number;
    dock?: boolean;
    onSpot?: ((spot: ChatSpot | null) => void) | null;
    onMiddle?: ((row: string | null) => void) | null;
    onNearTop?: (() => void) | null;
    date?: Snippet | null;
    contentClass?: string;
    children: Snippet;
  }

  let {
    follow = $bindable(true),
    asked = null,
    hasContent = true,
    bottomInset = 0,
    dock = false,
    onSpot = null,
    onMiddle = null,
    onNearTop = null,
    date = null,
    contentClass = "",
    children,
  }: Props = $props();

  const SCROLL_BUTTON_GAP = 12;
  const HALF = 2;

  let container = $state<HTMLDivElement | null>(null);
  let content = $state<HTMLDivElement | null>(null);
  let verticalScrollbar = $state(0);
  let containerWidth = $state(0);
  let contentWidth = $state(0);
  const centered = $derived(contentClass !== "" && contentWidth > 0 && contentWidth < containerWidth);
  const shift = $derived(centered ? verticalScrollbar / HALF : 0);
  let belowFold = $state(0);
  let viewport = $state(0);
  let horizontalScrollbar = $state(0);

  const place = new ScrollPlace({
    get follow() {
      return follow;
    },
    set follow(next) {
      follow = next;
    },
  });

  provideStickyHeads({ fills: [], level: 0 });
  provideColumnShift(() => shift);

  export const scrollToEnd = () => place.moveToEnd();

  export const holdAt = (spot: ChatSpot) => {
    if (container && topOf(container, spot) !== null) place.hold(() => container && topOf(container, spot));
    else scrollToEnd();
  };

  export const tailGap = () =>
    container && content ? content.getBoundingClientRect().bottom - container.getBoundingClientRect().bottom : 0;

  export const holdTail = (gap: number) => place.shift(tailGap() - gap);

  export const bringToTop = (target: Element | Range, below = 0) => {
    if (!container) return;
    const delta = target.getBoundingClientRect().top - container.getBoundingClientRect().top - below;
    place.moveTo(container.scrollTop + delta);
  };

  export const inView = (target: Element | Range) => {
    if (!container) return false;
    const box = target.getBoundingClientRect();
    const view = container.getBoundingClientRect();
    return box.top >= view.top && box.bottom <= view.bottom;
  };

  export const find = (selector: string) => container?.querySelector<HTMLElement>(selector) ?? null;

  export const holds = (node: Node) => container?.contains(node) ?? false;

  const changeInPlace = async (block: HTMLElement, change: () => void) => {
    if (!container) return change();
    const head = block.querySelector<HTMLElement>(":scope > [data-block-head]");
    const line = head ? Number.parseFloat(getComputedStyle(head).top) || 0 : 0;
    const below = block.getBoundingClientRect().top - container.getBoundingClientRect().top;
    const held = below < line || !place.atEnd;
    change();
    if (!held) return;
    await tick();
    bringToTop(block, Math.max(below, line));
  };

  provideChangeInPlace(changeInPlace);

  const measureScrollbar = () => {
    if (!container) return;
    verticalScrollbar = scrollbarWidth(container);
    horizontalScrollbar = container.offsetHeight - container.clientHeight;
  };

  const measureWidths = () => {
    if (!container || !content) return;
    containerWidth = container.clientWidth;
    contentWidth = content.clientWidth;
  };

  const onscroll = () => {
    if (!container || !content) return;
    onSpot?.(firstSpot(container, content.children));
    onMiddle?.(middleRow(container, content.children));
    belowFold = place.left;
    if (container.scrollTop < LOAD_MORE_PX) onNearTop?.();
  };

  $effect(() => {
    const element = container;
    const inner = content;
    const report = onMiddle;
    if (!element || !inner) return;
    measureScrollbar();
    measureWidths();
    const observer = new ResizeObserver(() => {
      measureScrollbar();
      measureWidths();
      belowFold = place.left;
      report?.(middleRow(element, inner.children));
      viewport = element.clientHeight;
      if (place.room <= 0) onNearTop?.();
    });
    observer.observe(element);
    observer.observe(inner);
    return () => observer.disconnect();
  });

  $effect(() => {
    if (asked !== null) untrack(scrollToEnd);
  });
</script>

<div class="relative h-full">
  <div
    bind:this={container}
    data-chat-viewport
    {onscroll}
    {@attach place.keep}
    {@attach dockArea(dock)}
    style:--viewport-shift={shift ? `${shift}px` : undefined}
    style:--viewport-inset={centered ? `calc(${(containerWidth - contentWidth) / HALF}px + var(--page-inset))` : undefined}
    class="selectable rounded-viewport isolate flex h-full flex-col overflow-x-hidden overflow-y-auto"
  >
    <div
      bind:this={content}
      class="scroll-rows relative shrink-0 {contentClass}"
      style:left={shift ? `${shift}px` : undefined}
    >
      {@render children()}
    </div>
  </div>

  {#if !follow && hasContent && viewport > 0 && (date || belowFold > viewport / HALF)}
    <div
      style="bottom: {SCROLL_BUTTON_GAP + horizontalScrollbar + bottomInset}px; right: {SCROLL_BUTTON_GAP +
        verticalScrollbar}px"
      class="absolute flex rounded-full bg-float text-on-surface-variant shadow-float"
    >
      {@render date?.()}
      <button
        type="button"
        {@attach keepFocus}
        onclick={scrollToEnd}
        title={t("SCROLL_TO_BOTTOM")}
        aria-label={t("SCROLL_TO_BOTTOM")}
        class="inline-flex size-8 cursor-pointer items-center justify-center rounded-full transition-colors hover:text-on-surface"
      >
        <ChevronsDown size={18} />
      </button>
    </div>
  {/if}
</div>
