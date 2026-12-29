<script lang="ts">
  import type { Snippet } from "svelte";
  import type { HTMLAttributes } from "svelte/elements";
  import { keepEnd } from "./keepEnd";
  import { usePull, type Refreshable } from "./pull.svelte";
  import PullIndicator from "./PullIndicator.svelte";
  import { CARD_SCROLL_CLASS } from "./scrollbar";
  import { rememberScroll } from "./scrollMemory";

  interface Props extends HTMLAttributes<HTMLDivElement>, Refreshable {
    scroller?: HTMLDivElement | null;
    memory?: string | null;
    frame?: string;
    children: Snippet;
  }

  let {
    refreshing = false,
    onRefresh,
    scroller = $bindable(null),
    memory = null,
    frame = "",
    class: className = "",
    children,
    ...rest
  }: Props = $props();

  const { pull, touches } = usePull(() => ({ refreshing, onRefresh }));

  $effect(() => {
    if (memory && scroller) return rememberScroll(scroller, memory);
  });
</script>

<div class="relative flex min-h-0 flex-col overflow-hidden bg-card {frame}">
  <div
    bind:this={scroller}
    {@attach keepEnd}
    {@attach onRefresh !== undefined && touches}
    {...rest}
    class="{CARD_SCROLL_CLASS} {className}"
  >
    {@render children()}
  </div>
  <PullIndicator {pull} {refreshing} />
</div>
