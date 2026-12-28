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
    checked?: boolean;
    title?: string;
    class?: string;
    trailingClass?: string;
    leading?: Snippet;
    trailing?: Snippet;
    children: Snippet;
  }

  const {
    onclick,
    onasideclick,
    onlongclick,
    oncontextmenu,
    enabled = true,
    hover = true,
    checked,
    title,
    class: className = "",
    trailingClass = "flex shrink-0 items-center",
    leading,
    trailing,
    children,
  }: Props = $props();

  const pressable = $derived(!!(onclick || onlongclick || oncontextmenu));
  const surfaceClass = $derived(`transition-colors ${hover && enabled ? "hover:bg-hover" : ""} ${className}`);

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

{#snippet button(look: string)}
  <button
    type="button"
    role={checked === undefined ? undefined : "switch"}
    aria-checked={checked}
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
    class="cursor-pointer text-left disabled:cursor-default {look}"
  >
    {@render children()}
  </button>
{/snippet}

{#if !pressable}
  <div {title} class={className}>
    {@render leading?.()}
    {@render children()}
    {#if trailing}
      <div class={trailingClass}>{@render trailing()}</div>
    {/if}
  </div>
{:else if leading || trailing}
  <div class="relative {surfaceClass}">
    {#if leading}
      <div class="press-aside flex shrink-0 items-center">{@render leading()}</div>
    {/if}
    {@render button("press-cover flex min-w-0 flex-1 items-center gap-[inherit]")}
    {#if trailing}
      <div class="press-aside {trailingClass}">{@render trailing()}</div>
    {/if}
  </div>
{:else}
  {@render button(surfaceClass)}
{/if}
