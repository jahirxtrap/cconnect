<script module lang="ts">
  export const TAB_PAGE_CLASS = "flex w-full shrink-0 snap-center flex-col";
</script>

<script lang="ts">
  import type { Snippet } from "svelte";
  import { animateScrollLeft } from "./animateScroll";

  interface Props {
    selected: number;
    onSelect: (index: number) => void;
    fit?: boolean;
    class?: string;
    children: Snippet;
  }

  const { selected, onSelect, fit = false, class: className = "", children }: Props = $props();

  let pager = $state<HTMLDivElement | null>(null);
  let height = $state<number | null>(null);
  let shown = 0;
  let placed: HTMLDivElement | null = null;
  let pages = 0;
  let settling = false;

  const pageAt = (index: number) => pager?.children[index] as HTMLElement | undefined;

  const startOf = (index: number) => (pageAt(index)?.offsetLeft ?? 0) - (pageAt(0)?.offsetLeft ?? 0);

  const heightOf = (index: number) => (pageAt(index)?.firstElementChild as HTMLElement | null | undefined)?.offsetHeight ?? 0;

  const spotOf = (node: HTMLElement) => {
    const last = node.children.length - 1;
    let low = 0;
    while (low < last && startOf(low + 1) <= node.scrollLeft) low++;
    const start = startOf(low);
    return low < last ? low + Math.max(0, node.scrollLeft - start) / (startOf(low + 1) - start || 1) : low;
  };

  const heightBetween = (spot: number) => {
    const low = heightOf(Math.floor(spot));
    return low + (heightOf(Math.ceil(spot)) - low) * (spot % 1);
  };

  const measure = (node: HTMLElement) => {
    if (fit) height = Math.abs(node.scrollLeft - startOf(shown)) < 1 ? null : heightBetween(spotOf(node));
  };

  $effect(() => {
    const node = pager;
    if (!node) return;
    const observer = new MutationObserver(() => (pages = node.children.length));
    observer.observe(node, { childList: true });
    return () => observer.disconnect();
  });

  $effect(() => {
    const index = selected;
    const node = pager;
    if (!node) return;
    const count = node.children.length;
    const far = placed !== node || count !== pages || Math.abs(index - shown) > 1;
    pages = count;
    if (placed === node && index === shown) return;
    placed = node;
    shown = index;
    const target = startOf(index);
    if (far) {
      node.scrollLeft = target;
      return;
    }
    measure(node);
    settling = true;
    void animateScrollLeft(node, target).then((last) => {
      if (last) settling = false;
    });
  });

  const onScroll = () => {
    if (!pager) return;
    const next = settling ? shown : Math.round(spotOf(pager));
    if (next !== shown) {
      shown = next;
      onSelect(shown);
    }
    measure(pager);
  };
</script>

<div
  bind:this={pager}
  onscroll={onScroll}
  style:height={height === null ? undefined : `${height}px`}
  class="no-scrollbar flex snap-x snap-mandatory overflow-x-auto overscroll-x-contain {fit
    ? 'overflow-y-hidden'
    : ''} {className}"
>
  {@render children()}
</div>
