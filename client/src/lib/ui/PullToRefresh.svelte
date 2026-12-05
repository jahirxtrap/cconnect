<script lang="ts">
  import type { Snippet } from "svelte";
  import { isTouch } from "$lib/platform";
  import { dockArea } from "./dockArea.svelte";
  import { PullState } from "./pull.svelte";
  import PullIndicator from "./PullIndicator.svelte";
  import { viewportScrollbar } from "./scrollbar";
  import { rememberScroll } from "./scrollMemory";

  interface Props {
    refreshing?: boolean;
    onRefresh?: (() => void) | null;
    scroller?: HTMLDivElement | null;
    memory?: string | null;
    onscroll?: () => void;
    onscrollend?: () => void;
    class?: string;
    children: Snippet;
  }

  let {
    refreshing = false,
    onRefresh = null,
    scroller = $bindable(null),
    memory = null,
    onscroll,
    onscrollend,
    class: className = "",
    children,
  }: Props = $props();

  const pull = new PullState();

  let tracking = false;
  let distance = 0;
  let lastY = 0;

  const enabled = $derived(isTouch && !!onRefresh);

  const onStart = (event: TouchEvent) => {
    if (!enabled || refreshing || pull.animating) return;
    lastY = event.touches[0].clientY;
    distance = 0;
    tracking = true;
  };

  const onMove = (event: TouchEvent) => {
    if (!tracking || !scroller) return;
    const y = event.touches[0].clientY;
    const delta = y - lastY;
    lastY = y;
    if (distance === 0 && (delta <= 0 || scroller.scrollTop > 0)) return;
    distance = Math.max(0, distance + delta);
    pull.drag(distance);
    if (distance > 0) event.preventDefault();
  };

  const onEnd = () => {
    if (!tracking) return;
    tracking = false;
    const pulled = distance;
    distance = 0;
    if (pull.release(pulled)) onRefresh?.();
  };

  const touches = (node: HTMLDivElement) => {
    node.addEventListener("touchstart", onStart, { passive: true });
    node.addEventListener("touchmove", onMove, { passive: false });
    node.addEventListener("touchend", onEnd);
    node.addEventListener("touchcancel", onEnd);
    return {
      destroy() {
        node.removeEventListener("touchstart", onStart);
        node.removeEventListener("touchmove", onMove);
        node.removeEventListener("touchend", onEnd);
        node.removeEventListener("touchcancel", onEnd);
      },
    };
  };

  $effect(() => {
    if (pull.dragging) return;
    pull.settle(refreshing ? 1 : 0);
  });

  $effect(() => () => pull.dispose());

  $effect(() => {
    if (memory && scroller) return rememberScroll(scroller, memory);
  });
</script>

<div class="relative min-h-0 flex-1">
  <div
    bind:this={scroller}
    use:touches
    use:viewportScrollbar
    use:dockArea={{ screen: true }}
    {onscroll}
    {onscrollend}
    class="rounded-viewport relative h-full overflow-x-hidden overflow-y-auto {className}"
  >
    <PullIndicator {pull} {refreshing} />
    {@render children()}
  </div>
</div>
