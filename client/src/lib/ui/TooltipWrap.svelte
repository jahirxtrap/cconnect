<script lang="ts">
  import type { Snippet } from "svelte";
  import { isTouch } from "$lib/platform";
  import { LONG_PRESS_MS } from "./press";
  import { windowTips } from "./windowTips.svelte";

  interface Props {
    label: string;
    class?: string;
    children: Snippet;
  }

  const { label, class: className = "", children }: Props = $props();

  const PRESS_SLOP = 10;

  let timer: ReturnType<typeof setTimeout> | null = null;

  let startX = 0;
  let startY = 0;

  const ownNode = (event: Event) => event.currentTarget as HTMLElement;

  const clear = () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  };

  const hide = (event: Event) => {
    clear();
    windowTips.unpin(ownNode(event));
  };

  const pressStart = (event: TouchEvent) => {
    const node = ownNode(event);
    const touch = event.touches[0];
    startX = touch.clientX;
    startY = touch.clientY;
    clear();
    timer = setTimeout(() => windowTips.pin(node, label, true), LONG_PRESS_MS);
  };

  const pressMove = (event: TouchEvent) => {
    const touch = event.touches[0];
    if (Math.abs(touch.clientX - startX) > PRESS_SLOP || Math.abs(touch.clientY - startY) > PRESS_SLOP) hide(event);
  };

  const enter = (event: MouseEvent) => {
    clear();
    windowTips.pin(ownNode(event), label, false);
  };
</script>

{#if isTouch}
  <span
    role="presentation"
    class={className}
    ontouchstart={pressStart}
    ontouchmove={pressMove}
    ontouchend={clear}
    ontouchcancel={clear}
  >
    {@render children()}
  </span>
{:else}
  <span role="presentation" class={className} onmouseenter={enter} onmouseleave={hide} onclick={hide}>
    {@render children()}
  </span>
{/if}
