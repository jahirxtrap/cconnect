<script lang="ts">
  import type { Snippet } from "svelte";
  import type { ModComponent } from "$lib/data/modModels";
  import { gridOf, gridStyle, provideGrid, ruleAxes } from "./modGrid";
  import { treeLine } from "./modStyle";
  import ModTree from "./ModTree.svelte";
  import type { ModSurface } from "./modSurface.svelte";

  interface Props {
    mods: ModSurface | null;
    component: ModComponent;
    instanceId: string;
    props: Record<string, unknown>;
    engine: Snippet<[Record<string, unknown>]>;
    eager?: boolean;
    inset?: boolean;
    line?: Snippet<[Record<string, unknown>]> | null;
    class?: string;
  }

  const {
    mods,
    component,
    instanceId,
    props,
    engine,
    eager = false,
    inset = false,
    line = null,
    class: className = "",
  }: Props = $props();

  const PROBE = "0000000000";

  let host = $state<HTMLElement | null>(null);
  let bed = $state.raw<DOMRectReadOnly>();
  let probe = $state<HTMLElement | null>(null);
  let sample = $state.raw<DOMRectReadOnly>();
  let entered = $state(false);
  const room = $derived(Math.round(bed?.width ?? 0));
  const probeWidth = $derived(Math.round(sample?.width ?? 0));
  const lineHeight = $derived(Math.round(sample?.height ?? 0));
  const seen = $derived(eager || entered);

  const surface = $derived(mods?.state.surface ? mods : null);
  const drawing = $derived(surface?.drawing(component, instanceId) ?? null);
  const tree = $derived.by(() => {
    if (!drawing?.tree || drawing.props?.isHidden === true) return null;
    return line ? treeLine(drawing.tree) : drawing.tree;
  });
  const axes = $derived(probeWidth ? ruleAxes(host, probe, lineHeight) : undefined);
  const grid = $derived(gridOf(room, probeWidth / PROBE.length, lineHeight, 0, axes));
  const columns = $derived(grid.columns);
  const shown = $derived(drawing?.props ?? props);
  const site = $derived({ component, instanceId });
  const sent = $derived(surface ? JSON.stringify($state.snapshot(props)) : "");

  provideGrid(() => grid);

  $effect(() => {
    if (!surface || !host || seen) return;
    const observer = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      entered = true;
      observer.disconnect();
    });
    observer.observe(host);
    return () => observer.disconnect();
  });

  $effect(() => {
    if (!surface || !seen || !columns) return;
    return surface.mount({ component, instanceId, props: JSON.parse(sent), columns, rows: 1, offset: 0 });
  });
</script>

{#snippet own()}{@render engine(shown)}{/snippet}

{#snippet inLine()}{@render line?.(shown)}{/snippet}

{#snippet bled()}<div class="-mx-(--page-inset)">{@render engine(shown)}</div>{/snippet}

<div
  bind:this={host}
  style={tree ? gridStyle(grid) : undefined}
  class="relative min-w-0 {className}"
>
  {#if surface}
    <span
      aria-hidden="true"
      bind:this={probe}
      bind:contentRect={sample}
      class="pointer-events-none invisible absolute top-0 left-0 font-mono text-body-md whitespace-pre">{PROBE}</span
    >
  {/if}
  <div bind:contentRect={bed} class={inset ? "mx-(--page-inset)" : ""}>
    {#if tree && surface}
      <div class="text-body-md text-on-surface">
        <ModTree node={tree} mods={surface} {site} engine={line ? inLine : inset ? bled : own} />
      </div>
    {:else}
      {@render (inset ? bled : own)()}
    {/if}
  </div>
</div>
