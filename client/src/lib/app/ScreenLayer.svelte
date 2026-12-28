<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import { quintOut } from "svelte/easing";
  import { prefersReducedMotion } from "svelte/motion";
  import { layout } from "$lib/platform/layout.svelte";
  import { FULL_VIEW_CLASS } from "$lib/screens/chat/paneChrome";
  import { SCREEN_EASING, SCREEN_MS } from "$lib/ui/motion";
  import { OWN_SWIPE } from "$lib/ui/swipe";
  import { screenLayers, type BackPull, type Layer } from "./screenLayers.svelte";
  import { holdTitleBarCover } from "./titleBarCover.svelte";

  interface Props {
    full?: boolean;
    kept?: boolean;
    shown?: boolean;
    covers?: boolean;
    element?: HTMLElement | null;
    class?: string;
    style?: string;
    children: Snippet;
  }

  let {
    full = false,
    kept = false,
    shown = true,
    covers = $bindable(false),
    element = $bindable(null),
    class: className = "",
    style = "",
    children,
  }: Props = $props();

  const TRAVEL = 24;
  const PULLED_TRAVEL = 6;
  const PULLED_SCALE = 0.1;
  const CORNER = 28;
  const CORNER_REACH = 3;
  const FADE_SHARE = 0.4;
  const SHADE = 0.24;

  const REST: BackPull = { progress: 0, side: 1, released: true };

  const moves = () => layout.mobile && !prefersReducedMotion.current;

  const frame = (away: number, { progress, side }: BackPull, leaving = false) => ({
    transform: `translateX(${side * (progress * PULLED_TRAVEL + away * TRAVEL)}%) scale(${1 - progress * PULLED_SCALE})`,
    opacity: `${Math.min(1, leaving ? Math.max(0, 1 - away / FADE_SHARE) : (1 - away) / FADE_SHARE)}`,
    borderRadius: `${CORNER * Math.min(1, progress * CORNER_REACH)}px`,
  });

  const slide = (_node: Element) => (options?: { direction: "in" | "out" }) => {
    const pull = screenLayers.pull ?? REST;
    return {
      duration: moves() ? SCREEN_MS : 0,
      easing: quintOut,
      css: (_t: number, away: number) => {
        const look = frame(away, pull, options?.direction === "out");
        return `transform: ${look.transform}; opacity: ${look.opacity}; border-radius: ${look.borderRadius}`;
      },
    };
  };

  const dim = (_node: Element) => ({ duration: moves() ? SCREEN_MS : 0, css: (t: number) => `opacity: ${t * SHADE}` });

  let layer = $state.raw<Layer | null>(null);
  let entering = $state(untrack(() => !kept && screenLayers.started));

  const held = $derived(layer !== null && screenLayers.top === layer ? screenLayers.pull : null);
  const pose = $derived.by(() => {
    if (!held) return "";
    const look = frame(0, held);
    return `transform: ${look.transform}; border-radius: ${look.borderRadius}; ${
      held.released ? `transition: transform ${SCREEN_MS}ms ${SCREEN_EASING}, border-radius ${SCREEN_MS}ms ${SCREEN_EASING}` : ""
    }`;
  });

  const leave = () => {
    if (layer) screenLayers.leave(layer);
    layer = null;
  };

  const rest = () => {
    if (held?.released) screenLayers.pull = null;
  };

  $effect.pre(() => {
    if (!shown) return;
    layer = screenLayers.enter();
    return leave;
  });

  $effect(() => {
    covers = layer !== null && !entering && !held;
  });

  let was = untrack(() => shown);

  $effect.pre(() => {
    if (!kept || shown === was) return;
    was = shown;
    const node = untrack(() => element);
    if (!node || !moves()) return;
    const pull = untrack(() => screenLayers.pull) ?? REST;
    const steps = shown ? [frame(1, REST), frame(1 - FADE_SHARE, REST), frame(0, REST)] : [frame(0, pull, true), frame(FADE_SHARE, pull, true), frame(1, pull, true)];
    node.animate(
      steps.map((step) => ({ ...step, visibility: "visible" })),
      { duration: SCREEN_MS, easing: SCREEN_EASING },
    );
  });
</script>

{#if layout.mobile && shown && !kept}
  <div
    transition:dim|global
    class="pointer-events-none {full ? 'fixed z-50' : 'absolute z-45'} inset-0 bg-black"
    style="opacity: {held ? SHADE : 0}"
  ></div>
{/if}
<div
  bind:this={element}
  transition:slide|global
  onintroend={() => (entering = false)}
  onoutrostart={leave}
  ontransitionend={(event) => event.target === event.currentTarget && rest()}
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
