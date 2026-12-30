<script lang="ts">
  import type { Snippet } from "svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import FloatTip from "./FloatTip.svelte";
  import { TIP_EDGE } from "./menuSurface";

  interface Props {
    text?: string;
    anchor: { x: number; top: number; bottom: number } | null;
    within?: HTMLElement | null;
    onDismiss?: (() => void) | null;
    class?: string;
    children?: Snippet;
  }

  const {
    text = "",
    anchor,
    within = null,
    onDismiss = null,
    class: className,
    children = undefined,
  }: Props = $props();

  let keyboardWhenShown: number | null = null;

  $effect(() => {
    const keyboard = layout.keyboard;
    if (anchor === null) {
      keyboardWhenShown = null;
      return;
    }
    if (keyboardWhenShown === null) {
      keyboardWhenShown = keyboard;
      return;
    }
    if (keyboard !== keyboardWhenShown) onDismiss?.();
  });

  $effect(() => {
    if (anchor === null || !onDismiss) return;
    const close = (event?: Event) => {
      const target = event?.target;
      if (within && target instanceof Node) {
        const unaffected = event?.type === "scroll" ? !target.contains(within) : within.contains(target);
        if (unaffected) return;
      }
      onDismiss();
    };
    const view = window.visualViewport;
    window.addEventListener("resize", close);
    window.addEventListener("scroll", close, true);
    window.addEventListener("pointerdown", close, true);
    window.addEventListener("touchmove", close, true);
    window.addEventListener("wheel", close, true);
    window.addEventListener("keydown", close, true);
    view?.addEventListener("resize", close);
    view?.addEventListener("scroll", close);
    return () => {
      window.removeEventListener("resize", close);
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("pointerdown", close, true);
      window.removeEventListener("touchmove", close, true);
      window.removeEventListener("wheel", close, true);
      window.removeEventListener("keydown", close, true);
      view?.removeEventListener("resize", close);
      view?.removeEventListener("scroll", close);
    };
  });

  const GAP = 4;
  const HALF = 2;
</script>

{#if anchor}
  {const { x, top, bottom } = $derived(anchor)}
  <FloatTip
    at={(width, height) => {
      const above = top - GAP - height;
      return { left: x - width / HALF, top: above >= layout.safeTop + TIP_EDGE ? above : bottom + GAP };
    }}
    class={className}
  >
    {#if children}{@render children()}{:else}{text}{/if}
  </FloatTip>
{/if}
