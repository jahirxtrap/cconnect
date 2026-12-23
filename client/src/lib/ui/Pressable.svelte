<script lang="ts">
  import type { Snippet } from "svelte";
  import { withMod } from "$lib/platform/shortcuts.svelte";
  import { LONG_PRESS_MS, TOUCH_SLOP } from "./press";

  const MIDDLE_BUTTON = 1;

  interface Props {
    onclick?: () => void;
    onasideclick?: () => void;
    onlongclick?: () => void;
    oncontextmenu?: () => void;
    enabled?: boolean;
    hover?: boolean;
    title?: string;
    class?: string;
    children: Snippet;
  }

  const {
    onclick,
    onasideclick,
    onlongclick,
    oncontextmenu,
    enabled = true,
    hover = true,
    title,
    class: className = "",
    children,
  }: Props = $props();

  let timer: ReturnType<typeof setTimeout> | null = null;
  let fired = $state(false);
  let startX = 0;
  let startY = 0;

  const cancel = () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  };

  const start = (event: PointerEvent) => {
    if (!onlongclick || !enabled || event.button !== 0) return;
    fired = false;
    startX = event.clientX;
    startY = event.clientY;
    timer = setTimeout(() => {
      fired = true;
      onlongclick();
    }, LONG_PRESS_MS);
  };

  const slip = (event: PointerEvent) => {
    if (Math.abs(event.clientX - startX) > TOUCH_SLOP || Math.abs(event.clientY - startY) > TOUCH_SLOP) cancel();
  };

  const activate = (event: MouseEvent) => {
    cancel();
    if (fired) {
      fired = false;
      return;
    }
    if (onasideclick && withMod(event)) onasideclick();
    else onclick?.();
  };

  const holdAutoscroll = (event: MouseEvent) => {
    if (onasideclick && event.button === MIDDLE_BUTTON) event.preventDefault();
  };

  const activateAside = (event: MouseEvent) => {
    if (event.button === MIDDLE_BUTTON) onasideclick?.();
  };
</script>

{#if onclick || onlongclick || oncontextmenu}
  <button
    type="button"
    disabled={!enabled}
    {title}
    onclick={activate}
    onauxclick={activateAside}
    onmousedown={holdAutoscroll}
    onpointerdown={start}
    onpointermove={slip}
    onpointerup={cancel}
    onpointercancel={cancel}
    onpointerleave={cancel}
    oncontextmenu={oncontextmenu || onlongclick
      ? (event) => {
          event.preventDefault();
          cancel();
          oncontextmenu?.();
        }
      : undefined}
    class="cursor-pointer text-left transition-colors disabled:cursor-default {hover
      ? 'enabled:hover:bg-hover'
      : ''} {className}"
  >
    {@render children()}
  </button>
{:else}
  <div {title} class={className}>{@render children()}</div>
{/if}
