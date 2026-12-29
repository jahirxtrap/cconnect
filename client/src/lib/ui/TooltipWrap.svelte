<script lang="ts">
  import type { Snippet } from "svelte";
  import { isTouch } from "$lib/platform";
  import { holdPress } from "./pointerGestures";
  import { windowTips } from "./windowTips.svelte";

  interface Props {
    label: string;
    class?: string;
    children: Snippet;
  }

  const { label, class: className = "", children }: Props = $props();

  const ownNode = (event: Event) => event.currentTarget as HTMLElement;

  const hold = (event: PointerEvent) => {
    const node = ownNode(event);
    holdPress(event, () => windowTips.pin(node, label, true), () => windowTips.unpin(node));
  };

  const enter = (event: MouseEvent) => windowTips.pin(ownNode(event), label, false);

  const hide = (event: Event) => windowTips.unpin(ownNode(event));
</script>

{#if isTouch}
  <span role="presentation" class={className} onpointerdown={hold}>
    {@render children()}
  </span>
{:else}
  <span role="presentation" class={className} onmouseenter={enter} onmouseleave={hide} onclick={hide}>
    {@render children()}
  </span>
{/if}
