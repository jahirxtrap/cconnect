<script lang="ts">
  import type { Snippet } from "svelte";
  import type { HTMLAttributes } from "svelte/elements";
  import { keepEnd } from "./keepEnd";
  import { usePull, type Pullable } from "./pull.svelte";
  import PullIndicator from "./PullIndicator.svelte";
  import { CARD_SCROLL_CLASS } from "./scrollbar";
  import { rememberScroll } from "./scrollMemory";

  interface Props extends HTMLAttributes<HTMLDivElement>, Pullable {
    scroller?: HTMLDivElement | null;
    memory?: string | null;
    frame?: string;
    children: Snippet;
  }

  let {
    refresh,
    pullable = true,
    scroller = $bindable(null),
    memory = null,
    frame = "",
    class: className = "",
    children,
    ...rest
  }: Props = $props();

  const { pull, touches } = usePull(() => ({ refresh, pullable }));

  $effect(() => {
    if (memory && scroller) return rememberScroll(scroller, memory);
  });
</script>

<div class="relative flex min-h-0 flex-col overflow-hidden bg-card {frame}">
  <div
    bind:this={scroller}
    {@attach keepEnd}
    {@attach refresh && touches}
    {...rest}
    class="{CARD_SCROLL_CLASS} {className}"
  >
    {@render children()}
  </div>
  <PullIndicator {pull} refreshing={refresh?.running ?? false} />
</div>
