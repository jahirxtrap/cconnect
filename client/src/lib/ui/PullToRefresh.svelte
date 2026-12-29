<script lang="ts">
  import type { Snippet } from "svelte";
  import { dockArea } from "./dockArea.svelte";
  import { usePull, type Refreshable } from "./pull.svelte";
  import PullIndicator from "./PullIndicator.svelte";
  import { rememberScroll } from "./scrollMemory";

  interface Props extends Refreshable {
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

  const { pull, touches } = usePull(() => ({ refreshing, onRefresh }));

  $effect(() => {
    if (memory && scroller) return rememberScroll(scroller, memory);
  });
</script>

<div class="relative min-h-0 flex-1">
  <div
    bind:this={scroller}
    {@attach touches}
    {@attach dockArea({ screen: true })}
    {onscroll}
    {onscrollend}
    class="rounded-viewport relative h-full overflow-x-hidden overflow-y-auto {className}"
  >
    <PullIndicator {pull} {refreshing} />
    {@render children()}
  </div>
</div>
