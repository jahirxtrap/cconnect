<script lang="ts">
  import type { Snippet } from "svelte";
  import { LONG_PRESS_MS, TOUCH_SLOP } from "./press";

  interface Props {
    onclick?: () => void;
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
    if (!onlongclick || !enabled) return;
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

  const activate = () => {
    cancel();
    if (fired) {
      fired = false;
      return;
    }
    onclick?.();
  };
</script>

{#if onclick || onlongclick || oncontextmenu}
  <button
    type="button"
    disabled={!enabled}
    {title}
    onclick={activate}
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
