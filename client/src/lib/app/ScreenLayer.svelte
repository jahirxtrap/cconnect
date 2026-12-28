<script lang="ts">
  import type { Snippet } from "svelte";
  import { FULL_VIEW_CLASS } from "$lib/screens/chat/paneChrome";
  import { OWN_SWIPE } from "$lib/ui/swipe";
  import { screenLayers, type Layer } from "./screenLayers.svelte";
  import { holdTitleBarCover } from "./titleBarCover.svelte";

  interface Props {
    full?: boolean;
    shown?: boolean;
    covers?: boolean;
    element?: HTMLElement | null;
    class?: string;
    style?: string;
    children: Snippet;
  }

  let {
    full = false,
    shown = true,
    covers = $bindable(false),
    element = $bindable(null),
    class: className = "",
    style = "",
    children,
  }: Props = $props();

  const PULLED_TRAVEL = 6;
  const PULLED_SCALE = 0.1;
  const CORNER = 28;
  const CORNER_REACH = 3;

  let layer = $state.raw<Layer | null>(null);

  const held = $derived(layer !== null && screenLayers.top === layer ? screenLayers.pull : null);
  const pose = $derived(
    held
      ? `transform: translateX(${held.side * held.progress * PULLED_TRAVEL}%) scale(${1 - held.progress * PULLED_SCALE}); border-radius: ${CORNER * Math.min(1, held.progress * CORNER_REACH)}px`
      : "",
  );

  $effect.pre(() => {
    if (!shown) return;
    const entered = screenLayers.enter();
    layer = entered;
    return () => {
      screenLayers.leave(entered);
      layer = null;
    };
  });

  $effect(() => {
    covers = layer !== null && !held;
  });
</script>

{#if held}
  <div class="pointer-events-none {full ? 'fixed z-50' : 'absolute z-45'} inset-0 bg-black/24"></div>
{/if}
<div
  bind:this={element}
  {...full ? { ...OWN_SWIPE, "data-full-view": "" } : {}}
  {@attach full && holdTitleBarCover}
  inert={!shown}
  class="{full ? FULL_VIEW_CLASS : 'safe-area absolute inset-0 z-45 flex flex-col bg-background text-on-background'} {held
    ? 'overflow-clip shadow-2xl'
    : ''} {shown ? '' : 'invisible'} {className}"
  style="{style}; {pose}"
>
  {@render children()}
</div>
