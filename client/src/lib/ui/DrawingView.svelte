<script lang="ts">
  import { drawInto } from "$lib/markdown/drawing";

  interface Props {
    svg: string;
    drawn?: SVGSVGElement | null;
    class?: string;
  }

  let { svg, drawn = $bindable(null), class: className = "" }: Props = $props();

  const REDRAW_INTERVAL_MS = 200;

  let host = $state<HTMLDivElement | null>(null);
  let drawnAt = 0;

  const markup = $derived(svg);

  $effect(() => {
    const target = host;
    const source = markup;
    if (!target) return;
    const draw = () => {
      drawnAt = performance.now();
      drawn = drawInto(target, source);
    };
    const wait = drawnAt + REDRAW_INTERVAL_MS - performance.now();
    if (!drawnAt || wait <= 0) return draw();
    const timer = setTimeout(draw, wait);
    return () => clearTimeout(timer);
  });
</script>

<div bind:this={host} class={className}></div>
