<script lang="ts">
  import type { Snippet } from "svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { isTouch } from "$lib/platform";
  import { shortcuts } from "$lib/platform/shortcuts.svelte";
  import ContextMenu from "./ContextMenu.svelte";
  import { ON_MEDIA_CLASS } from "./mediaFrame";
  import { menuPointOf } from "./menuSurface";
  import { holdPress } from "./pointerGestures";
  import { NEUTRAL_PRESS_CLASS } from "./press";
  import { windowTips } from "./windowTips.svelte";

  interface Props {
    label: string;
    shortcut?: string;
    onclick?: (event: MouseEvent) => void;
    onpointerdown?: (event: PointerEvent) => void;
    enabled?: boolean;
    needsServer?: boolean;
    tooltip?: boolean;
    active?: boolean;
    selected?: boolean;
    onMedia?: boolean;
    inheritColor?: boolean;
    class?: string;
    menu?: Snippet;
    children: Snippet;
    [key: string]: unknown;
  }

  const {
    label,
    shortcut,
    onclick,
    onpointerdown,
    enabled = true,
    needsServer = false,
    tooltip = true,
    active = false,
    selected = false,
    onMedia = false,
    inheritColor = false,
    class: className = "",
    menu,
    children,
    ...rest
  }: Props = $props();

  const BASE_CLASS =
    "no-callout inline-flex shrink-0 cursor-pointer touch-manipulation items-center justify-center rounded-full transition-colors disabled:cursor-default disabled:opacity-40";
  const ACTIVE_CLASS = `text-accent enabled:hover:bg-hover ${NEUTRAL_PRESS_CLASS}`;
  const SELECTED_CLASS = `bg-surface-variant text-accent ${NEUTRAL_PRESS_CLASS}`;
  const IDLE_CLASS = "text-on-surface-variant enabled:hover:bg-hover enabled:hover:text-on-surface";
  const MEDIA_CLASS = `${ON_MEDIA_CLASS} enabled:hover:bg-white/15`;
  const INHERIT_CLASS = `enabled:hover:bg-hover ${NEUTRAL_PRESS_CLASS}`;

  const SIZE_CLASS = /(^|\s)(size|w|h)-\S+/;
  const ICON_SIZE_CLASS = /\[&_svg\]:size-/;
  const SMALL_CLASS = /(^|\s)size-[67](\s|$)/;
  const DEFAULT_SIZE = "size-8";

  const iconSize = $derived(
    ICON_SIZE_CLASS.test(className) ? "" : SMALL_CLASS.test(className) ? "[&_svg]:size-4" : "[&_svg]:size-4.5",
  );

  const TRIGGER_CLASS = $derived(
    `${BASE_CLASS} ${selected ? SELECTED_CLASS : active ? ACTIVE_CLASS : onMedia ? MEDIA_CLASS : inheritColor ? INHERIT_CLASS : IDLE_CLASS} ${SIZE_CLASS.test(className) ? "" : DEFAULT_SIZE} ${iconSize} ${className}`,
  );

  const usable = $derived(enabled && rest.disabled !== true && serverStatus.allows(needsServer));
  const hint = $derived(shortcut ? shortcuts.hint(shortcut) : "");
  const keyshortcuts = $derived(shortcut ? shortcuts.aria(shortcut) : undefined);

  let context = $state<ContextMenu | null>(null);
  let longPressed = false;

  let lastX = Number.NaN;
  let lastY = Number.NaN;

  const ownNode = (event: Event) => event.currentTarget as HTMLElement;

  const leave = (event: PointerEvent) => {
    lastX = Number.NaN;
    lastY = Number.NaN;
    windowTips.unpoint(ownNode(event));
  };

  const show = (event: PointerEvent) => {
    if (event.pointerType === "touch" || !usable) return;
    const moved = event.clientX !== lastX || event.clientY !== lastY;
    lastX = event.clientX;
    lastY = event.clientY;
    if (moved) windowTips.point(ownNode(event), () => label, () => hint);
  };

  const hold = (event: PointerEvent) => {
    const node = ownNode(event);
    longPressed = false;
    holdPress(
      event,
      () => {
        longPressed = true;
        if (context) context.show(node, null);
        else windowTips.pin(node, label, true);
      },
      () => windowTips.unpin(node),
    );
  };

  const openMenu = (event: MouseEvent) => {
    event.preventDefault();
    if (!context) return;
    const node = ownNode(event);
    windowTips.unpoint(node);
    context.show(menuPointOf(event) ?? node, null);
  };

  const activate = (event: MouseEvent) => {
    event.stopPropagation();
    if (longPressed) {
      longPressed = false;
      return;
    }
    windowTips.unpoint(ownNode(event));
    onclick?.(event);
  };

  const press = (event: PointerEvent) => {
    onpointerdown?.(event);
    if (tooltip && isTouch && usable && event.pointerType === "touch") hold(event);
  };

  const touchHandlers = {
    oncontextmenu: (event: MouseEvent) => event.preventDefault(),
  };

  const pointerHandlers = {
    onpointermove: show,
    onpointerleave: leave,
    onblur: (event: FocusEvent) => windowTips.unpoint(ownNode(event)),
  };

  const tipHandlers = $derived(!tooltip ? {} : isTouch ? touchHandlers : pointerHandlers);
</script>

<button
  type="button"
  aria-label={label}
  aria-keyshortcuts={keyshortcuts}
  onclick={activate}
  onpointerdown={press}
  oncontextmenu={openMenu}
  {...tipHandlers}
  class={TRIGGER_CLASS}
  {...rest}
  disabled={!usable}
>
  {@render children()}
</button>

{#if menu}
  <ContextMenu bind:this={context} {label} children={menu} />
{/if}
