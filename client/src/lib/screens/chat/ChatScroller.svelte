<script lang="ts">
  import ChevronsDown from "@lucide/svelte/icons/chevrons-down";
  import { tick, type Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { keepFocus } from "$lib/ui/keepFocus";
  import { dockArea } from "$lib/ui/dockArea.svelte";
  import { LOAD_MORE_PX } from "$lib/ui/paging";
  import { scrollbarWidth, viewportScrollbar } from "$lib/ui/scrollbar";
  import type { BlockExpansion } from "./blockExpansion.svelte";
  import { provideCollapseInPlace, provideStickyHeads } from "./blocks/stickyHeads";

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
  const TOP_LINE = "0px 0px -100% 0px";
  const HALF_SCROLLBAR = "calc(var(--scrollbar-width, 0px) / 2)";

  let container = $state<HTMLDivElement | null>(null);
  let content = $state<HTMLDivElement | null>(null);
  let containerWidth = $state(0);
  let contentWidth = $state(0);
  const centered = $derived(contentClass !== "" && contentWidth > 0 && contentWidth < containerWidth);
  let belowFold = $state(0);
  let viewport = $state(0);
  let horizontalScrollbar = $state(0);
  let ownTop = -1;
  let pendingTop: number | null = null;

  let pinned: HTMLElement | null = null;
  let stuck: HTMLElement | null = null;

  provideStickyHeads([]);

  const endOf = () => (container ? container.scrollHeight - container.clientHeight : 0);

  export const distanceToBottom = () => (container ? endOf() - container.scrollTop : 0);

  export const distanceToTop = () => container?.scrollTop ?? 0;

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

  export const offsetOf = (node: HTMLElement) => node.offsetTop - (content?.offsetTop ?? 0);

  export const topEdge = () => container?.getBoundingClientRect().top;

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

  export const items = (): HTMLCollection | null => content?.children ?? null;

  export const find = (selector: string) => container?.querySelector<HTMLElement>(selector) ?? null;

  export const holds = (node: Node) => container?.contains(node) ?? false;

  const firstVisible = (): HTMLElement | null => {
    if (!content) return null;
    const items = content.children;
    const top = distanceToTop();
    let low = 0;
    let high = items.length - 1;
    let found: HTMLElement | null = null;
    while (low <= high) {
      const middle = (low + high) >> 1;
      const node = items[middle] as HTMLElement;
      if (offsetOf(node) + node.offsetHeight > top) {
        found = node;
        high = middle - 1;
      } else {
        low = middle + 1;
      }
    }
    return found;
  };

  const deepestHead = (block: HTMLElement, edge: number): HTMLElement | null => {
    let owner = block;
    let head = owner.querySelector<HTMLElement>(":scope > [data-block-head]");
    let line = edge + (head?.offsetHeight ?? 0);
    for (;;) {
      const inner = [...owner.querySelectorAll<HTMLElement>(":scope > [data-block-body] [data-block]")].find((candidate) => {
        if (candidate.parentElement?.closest("[data-block]") !== owner || !candidate.querySelector(":scope > [data-block-body]")) {
          return false;
        }
        const { top, bottom } = candidate.getBoundingClientRect();
        return top < line && bottom > line;
      });
      if (!inner) return head;
      owner = inner;
      head = inner.querySelector<HTMLElement>(":scope > [data-block-head]");
      line += head?.offsetHeight ?? 0;
    }
  };

  const updatePinned = () => {
    const edge = topEdge();
    let row: HTMLElement | null = null;
    let block: HTMLElement | null = null;
    for (let node = edge === undefined ? null : firstVisible(); node; node = node.nextElementSibling as HTMLElement | null) {
      const candidate = node.querySelector<HTMLElement>("[data-block]");
      if ((candidate ?? node).getBoundingClientRect().top - (edge ?? 0) >= 0) break;
      if (!candidate) continue;
      if (!candidate.querySelector("[data-block-body]")) continue;
      row = node;
      block = candidate;
    }
    pinned = row;
    const head = block ? deepestHead(block, edge ?? 0) : null;
    if (head === stuck) return;
    stuck?.removeAttribute("data-stuck");
    head?.setAttribute("data-stuck", "");
    stuck = head;
  };

  export const refreshHeader = () => updatePinned();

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
    updatePinned();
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
    if (pinned?.querySelector("[data-block-body] [data-block-body]")) updatePinned();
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
      updatePinned();
      onMove?.();
    });
    observer.observe(element);
    observer.observe(inner);
    return () => observer.disconnect();
  });

  $effect(() => {
    const element = container;
    const inner = content;
    if (!element || !inner) return;
    const crossing = new IntersectionObserver(updatePinned, { root: element, rootMargin: TOP_LINE });
    for (const row of inner.children) crossing.observe(row);
    const rows = new MutationObserver((records) => {
      for (const record of records) {
        for (const node of record.removedNodes) if (node instanceof Element) crossing.unobserve(node);
        for (const node of record.addedNodes) if (node instanceof Element) crossing.observe(node);
      }
    });
    rows.observe(inner, { childList: true });
    return () => {
      rows.disconnect();
      crossing.disconnect();
    };
  });
</script>

<div class="relative h-full">
  <div
    bind:this={container}
    data-chat-viewport
    {onscroll}
    use:viewportScrollbar
    use:dockArea={dock}
    style:--viewport-shift={centered ? HALF_SCROLLBAR : undefined}
    style:--viewport-inset={centered ? `calc(${(containerWidth - contentWidth) / HALF}px + var(--page-inset))` : undefined}
    class="selectable rounded-viewport isolate flex h-full flex-col overflow-x-hidden overflow-y-auto"
  >
    <div
      bind:this={content}
      class="relative shrink-0 {contentClass}"
      style:left={centered ? HALF_SCROLLBAR : undefined}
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
