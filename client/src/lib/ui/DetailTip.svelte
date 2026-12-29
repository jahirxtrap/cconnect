<script lang="ts">
  import { Tooltip } from "bits-ui";
  import type { Snippet } from "svelte";
  import { isTouch } from "$lib/platform";
  import { layout } from "$lib/platform/layout.svelte";
  import { holdFocus, keepFocus } from "./keepFocus";
  import { TOOLTIP_CLASS } from "./menuSurface";
  import { TOUCH_TIP_MS } from "./motion";
  import TouchTip from "./TouchTip.svelte";
  import { tipAnchorOf } from "./windowTips.svelte";

  interface Props {
    label: string;
    shown?: boolean;
    onClosed?: (() => void) | null;
    class?: string;
    tipClass?: string;
    trigger: Snippet;
    children: Snippet;
  }

  let {
    label,
    shown = $bindable(false),
    onClosed = null,
    class: className = "",
    tipClass,
    trigger,
    children,
  }: Props = $props();

  let button = $state<HTMLElement | null>(null);

  const anchor = $derived(shown && button ? tipAnchorOf(button) : null);

  const show = (next: boolean) => {
    if (next === shown) return;
    shown = next;
    if (!next) onClosed?.();
  };

  $effect(() => {
    if (!isTouch || !shown) return;
    const timer = setTimeout(() => show(false), TOUCH_TIP_MS);
    return () => clearTimeout(timer);
  });
</script>

{#if isTouch}
  <button bind:this={button} type="button" {@attach keepFocus} onclick={() => show(!shown)} aria-label={label} class={className}>
    {@render trigger()}
  </button>
  <TouchTip {anchor} within={button} onDismiss={() => show(false)} class={tipClass}>
    {@render children()}
  </TouchTip>
{:else}
  <Tooltip.Provider>
    <Tooltip.Root delayDuration={0} open={shown} onOpenChange={show}>
      <Tooltip.Trigger onmousedown={holdFocus} aria-label={label} class={className}>
        {@render trigger()}
      </Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content sideOffset={4} collisionPadding={layout.menuPadding} class="z-75 {TOOLTIP_CLASS} {tipClass ?? ''}">
          {@render children()}
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  </Tooltip.Provider>
{/if}
