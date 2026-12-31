<script lang="ts">
  import type { Snippet } from "svelte";
  import { clicksAside, MAIN_BUTTON, MIDDLE_BUTTON } from "$lib/platform/shortcuts.svelte";
  import { holdPress } from "./pointerGestures";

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

  let release: (() => void) | null = null;
  let fired = $state(false);

  const start = (event: PointerEvent) => {
    if (!onlongclick || !enabled || event.button !== MAIN_BUTTON) return;
    fired = false;
    release = holdPress(event, () => {
      fired = true;
      onlongclick();
    });
  };

  const activate = (event: MouseEvent) => {
    if (fired) {
      fired = false;
      return;
    }
    if (onasideclick && clicksAside(event)) onasideclick();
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
    oncontextmenu={oncontextmenu || onlongclick
      ? (event) => {
          event.preventDefault();
          release?.();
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
