<script lang="ts">
  import VeilBand from "../VeilBand.svelte";
  import { windowVeil } from "../windowVeil";
  import { columnShift } from "./stickyHeads";

  interface Props {
    fills: string[];
    rounded?: boolean;
  }

  const { fills, rounded = true }: Props = $props();

  type Box = { left: number; top: number; width: number; height: number };
  type Span = { left: number; width: number };

  const host = windowVeil();
  const shift = columnShift();
  const veil = $derived(host?.veil() ?? null);
  const outermost = $derived(fills.length === 1);

  let probe = $state<HTMLDivElement | null>(null);
  let anchor = $state<HTMLDivElement | null>(null);
  let strip = $state<Box | null>(null);
  let spans = $state<Span[]>([]);
  let reach = $state({ left: 0, right: 0 });
  let art = $state<Box | null>(null);
  let band = $state<Box | null>(null);
  let remeasure: (() => void) | null = null;

  const boxOf = (element: Element): Box => {
    const { left, top, width, height } = element.getBoundingClientRect();
    return { left, top, width, height };
  };

  const within = (box: Box, from: Box): Box => ({ ...box, left: box.left - from.left, top: box.top - from.top });

  const place = (box: Box) => `left: ${box.left}px; top: ${box.top}px; width: ${box.width}px; height: ${box.height}px`;

  const chainOf = (element: Element, length: number): HTMLElement[] => {
    const blocks: HTMLElement[] = [];
    for (let node = element.closest<HTMLElement>("[data-block]"); node && blocks.length < length; node = node.parentElement?.closest<HTMLElement>("[data-block]") ?? null) {
      blocks.unshift(node);
    }
    return blocks;
  };

  const clip = $derived(outermost ? "inset(0)" : `inset(0 -${reach.right}px 0 -${reach.left}px)`);

  $effect(() => {
    const element = probe;
    const origin = anchor;
    const viewport = element?.closest("[data-chat-viewport]");
    if (!element || !origin || !viewport) return;
    const blocks = chainOf(element, fills.length);
    const source = element.closest("[data-art-host]")?.querySelector<HTMLElement>(":scope > [data-window-art]") ?? null;
    const veiled = source ? (element.closest("[data-veil-card]")?.querySelector<HTMLElement>("[data-veil-band]") ?? null) : null;
    const measure = () => {
      const port = boxOf(viewport);
      const head = boxOf(element);
      const outer = boxOf(blocks[0]);
      const stacked = element.parentElement ? Number.parseFloat(getComputedStyle(element.parentElement).top) || 0 : 0;
      const lane = { left: outer.left, top: port.top + stacked, width: outer.width, height: head.height };
      strip = within(lane, boxOf(origin));
      spans = blocks.map((block) => {
        const box = boxOf(block);
        return { left: box.left - outer.left, width: box.width };
      });
      reach = { left: head.left - outer.left, right: outer.left + outer.width - head.left - head.width };
      art = source ? within(boxOf(source), lane) : null;
      band = veiled ? within(boxOf(veiled), lane) : null;
    };
    measure();
    remeasure = measure;
    const observer = new ResizeObserver(measure);
    for (const node of [element, viewport, ...blocks, source, veiled]) if (node) observer.observe(node);
    return () => {
      observer.disconnect();
      remeasure = null;
    };
  });

  $effect(() => {
    void shift?.();
    remeasure?.();
  });
</script>

<div bind:this={probe} aria-hidden="true" class="pointer-events-none absolute inset-0 -z-10" style="clip-path: {clip}">
  <div bind:this={anchor} class="fixed top-0 left-0"></div>
  {#if strip}
    <div class="fixed overflow-hidden" style={place(strip)}>
      {#if host && art}
        <div class="absolute bg-background" style={place(art)}>
          {@render host.still()}
        </div>
        {#if veil && band}
          <div class="absolute" style={place(band)}>
            <VeilBand tint={veil.tint} opacity={veil.opacity} column={host.column()} />
          </div>
        {/if}
      {/if}
      {#each spans as span, index (index)}
        <div
          class="absolute inset-y-0 {fills[index]} {rounded && index === spans.length - 1 ? 'rounded-t-panel' : ''}"
          style="left: {span.left}px; width: {span.width}px"
        ></div>
      {/each}
    </div>
  {/if}
</div>
