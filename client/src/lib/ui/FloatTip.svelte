<script lang="ts">
  import { Portal } from "bits-ui";
  import type { Snippet } from "svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { TIP_EDGE, TOOLTIP_CLASS } from "./menuSurface";

  interface Props {
    at: (width: number, height: number) => { left: number; top: number };
    class?: string;
    children: Snippet;
  }

  const { at, class: className = "whitespace-nowrap", children }: Props = $props();

  let width = $state(0);
  let height = $state(0);

  const within = (value: number, size: number, from: number, to: number) =>
    Math.max(from + TIP_EDGE, Math.min(value, to - size - TIP_EDGE));

  const spot = $derived(at(width, height));
  const left = $derived(within(spot.left, width, layout.safeLeft, window.innerWidth - layout.safeRight));
  const top = $derived(within(spot.top, height, layout.safeTop, window.innerHeight - layout.safeBottom));
</script>

<Portal>
  <div
    bind:clientWidth={width}
    bind:clientHeight={height}
    style="left: {left}px; top: {top}px"
    class="pointer-events-none fixed z-75 {className} {TOOLTIP_CLASS}"
  >
    {@render children()}
  </div>
</Portal>
