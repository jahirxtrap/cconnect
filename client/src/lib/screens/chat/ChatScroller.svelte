<script lang="ts">
  import ChevronsDown from "@lucide/svelte/icons/chevrons-down";
  import { tick, type Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { keepFocus } from "$lib/ui/keepFocus";
  import { dockArea } from "$lib/ui/dockArea.svelte";
  import { LOAD_MORE_PX } from "$lib/ui/paging";
  import { scrollbarWidth, viewportScrollbar } from "$lib/ui/scrollbar";
  import type { BlockExpansion } from "./blockExpansion.svelte";
  import { provideCollapseInPlace, provideColumnShift, provideStickyHeads } from "./blocks/stickyHeads";

  interface Props {
    follow?: boolean;
    verticalScrollbar?: number;
    hasContent?: boolean;
    bottomInset?: number;
    dock?: boolean;
    onScroll?: ((top: number) => void) | null;
    onNearTop?: (() => void) | null;
    onMove?: (() => void) | null;
    contentClass?: string;
    children: Snippet;
  }

  let {
    follow = $bindable(true),
    verticalScrollbar = $bindable(0),
    hasContent = true,
    bottomInset = 0,
    dock = false,
    onScroll = null,
    onNearTop = null,
    onMove = null,
    contentClass = "",
    children,
  }: Props = $props();

  const AT_BOTTOM_PX = 4;
  const OWN_TOP_PX = 1;
  const SCROLL_BUTTON_GAP = 12;
  const HALF = 2;
  const FILLED_VIEWPORTS = 1.5;

  let container = $state<HTMLDivElement | null>(null);
  let content = $state<HTMLDivElement | null>(null);
  let containerWidth = $state(0);
  let contentWidth = $state(0);
  const centered = $derived(contentClass !== "" && contentWidth > 0 && contentWidth < containerWidth);
  const shift = $derived(centered ? verticalScrollbar / HALF : 0);
  let belowFold = $state(0);
  let viewport = $state(0);
  let horizontalScrollbar = $state(0);
  let ownTop = -1;
  let pendingTop: number | null = null;

  provideStickyHeads([]);
  provideColumnShift(() => shift);

  const endOf = () => (container ? container.scrollHeight - container.clientHeight : 0);

  export const distanceToBottom = () => (container ? endOf() - container.scrollTop : 0);

  export const distanceToTop = () => container?.scrollTop ?? 0;

  export const short = () => !!container && !!content && content.offsetHeight < container.clientHeight * FILLED_VIEWPORTS;

  export const atBottom = () =>
    !container || container.scrollHeight <= container.clientHeight || distanceToBottom() <= AT_BOTTOM_PX;

  export const scrollTo = (top: number) => {
    if (!container) return;
    container.scrollTop = Math.max(0, Math.min(top, endOf()));
    ownTop = container.scrollTop;
    follow = distanceToBottom() <= AT_BOTTOM_PX;
  };

  export const scrollToEnd = () => {
    if (!container) return;
    pendingTop = null;
    container.scrollTop = container.scrollHeight;
    ownTop = container.scrollTop;
    follow = true;
  };

  export const holdAt = (top: number) => {
    pendingTop = top;
    scrollTo(top);
  };

  export const scrollFromEnd = (distance: number) => {
    const target = endOf() - distance;
    if (pendingTop === null) scrollTo(target);
    else holdAt(target);
  };

  export const tailGap = () =>
    container && content ? content.getBoundingClientRect().bottom - container.getBoundingClientRect().bottom : 0;

  export const holdTail = (gap: number) => {
    if (!container) return;
    const target = container.scrollTop + (tailGap() - gap);
    if (pendingTop === null) scrollTo(target);
    else holdAt(target);
  };

  export const bringToTop = (target: Element | Range, below = 0) => {
    if (!container) return;
    const delta = target.getBoundingClientRect().top - container.getBoundingClientRect().top - below;
    scrollTo(container.scrollTop + delta);
  };

  export const inView = (target: Element | Range) => {
    if (!container) return false;
    const box = target.getBoundingClientRect();
    const view = container.getBoundingClientRect();
    return box.top >= view.top && box.bottom <= view.bottom;
  };

  export const rowOffset = (row: Element) => (container ? row.getBoundingClientRect().top - container.getBoundingClientRect().top : 0);

  export const firstInView = (): Element | null => {
    if (!container || !content) return null;
    const edge = container.getBoundingClientRect().top;
    const rows = content.children;
    let low = 0;
    let high = rows.length - 1;
    while (low < high) {
      const middle = Math.floor((low + high) / HALF);
      if (rows[middle].getBoundingClientRect().bottom > edge) high = middle;
      else low = middle + 1;
    }
    return rows[low] ?? null;
  };

  export const holdRow = (row: Element, offset: number) => {
    if (container) holdAt(container.scrollTop + rowOffset(row) - offset);
  };

  export const items = (): HTMLCollection | null => content?.children ?? null;

  export const find = (selector: string) => container?.querySelector<HTMLElement>(selector) ?? null;

  export const holds = (node: Node) => container?.contains(node) ?? false;

  export const grow = async (change: () => void) => {
    const pinnedToEnd = atBottom();
    change();
    if (!pinnedToEnd) return;
    await tick();
    scrollToEnd();
  };

  const collapseInPlace = async (block: HTMLElement, collapse: () => void) => {
    const head = block.querySelector<HTMLElement>(":scope > [data-block-head]");
    const line = head ? Number.parseFloat(getComputedStyle(head).top) || 0 : 0;
    const stuck = !!container && block.getBoundingClientRect().top < container.getBoundingClientRect().top + line;
    collapse();
    if (!stuck) return;
    await tick();
    bringToTop(block, line);
  };

  provideCollapseInPlace(collapseInPlace);

  export const toggleBlock = (id: number, expansion: BlockExpansion, key: number | string = id, shown = expansion.isOpen(key)) =>
    grow(() => expansion.set(key, !shown));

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
    if (!container) return;
    const top = container.scrollTop;
    const ours = Math.abs(top - ownTop) <= OWN_TOP_PX;
    ownTop = -1;
    if (!ours) pendingTop = null;
    onScroll?.(top);
    belowFold = distanceToBottom();
    if (!ours) follow = belowFold <= AT_BOTTOM_PX;
    onMove?.();
    if (distanceToTop() < LOAD_MORE_PX) onNearTop?.();
  };

  $effect(() => {
    const element = container;
    const inner = content;
    if (!element || !inner) return;
    measureScrollbar();
    measureWidths();
    const observer = new ResizeObserver(() => {
      measureScrollbar();
      measureWidths();
      if (pendingTop !== null) scrollTo(pendingTop);
      else if (follow) scrollToEnd();
      belowFold = distanceToBottom();
      viewport = element.clientHeight;
      onMove?.();
    });
    observer.observe(element);
    observer.observe(inner);
    return () => observer.disconnect();
  });
</script>

<div class="relative h-full">
  <div
    bind:this={container}
    data-chat-viewport
    {onscroll}
    use:viewportScrollbar
    use:dockArea={dock}
    style:--viewport-shift={shift ? `${shift}px` : undefined}
    style:--viewport-inset={centered ? `calc(${(containerWidth - contentWidth) / HALF}px + var(--page-inset))` : undefined}
    class="selectable rounded-viewport isolate flex h-full flex-col overflow-x-hidden overflow-y-auto"
  >
    <div
      bind:this={content}
      class="relative shrink-0 {contentClass}"
      style:left={shift ? `${shift}px` : undefined}
    >
      {@render children()}
    </div>
  </div>

  {#if !follow && hasContent && viewport > 0 && belowFold > viewport / HALF}
    <button
      type="button"
      use:keepFocus
      onclick={scrollToEnd}
      title={t("SCROLL_TO_BOTTOM")}
      aria-label={t("SCROLL_TO_BOTTOM")}
      style="bottom: {SCROLL_BUTTON_GAP + horizontalScrollbar + bottomInset}px; right: {SCROLL_BUTTON_GAP +
        verticalScrollbar}px"
      class="absolute inline-flex size-8 cursor-pointer items-center justify-center rounded-full bg-float text-on-surface-variant shadow-float transition-colors hover:text-on-surface"
    >
      <ChevronsDown size={18} />
    </button>
  {/if}
</div>
