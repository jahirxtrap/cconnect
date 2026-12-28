<script lang="ts">
  import ChevronLeft from "@lucide/svelte/icons/chevron-left";
  import { DropdownMenu } from "bits-ui";
  import { holdFocus } from "./keepFocus";
  import { focusFromKeyboard } from "./keyboardNavigation.svelte";
  import type { Snippet } from "svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import MenuScrim from "./MenuScrim.svelte";
  import { provideMenuDrill } from "./menuDrill.svelte";
  import { provideMenuHead } from "./menuHead.svelte";
  import {
    MENU_CONTENT_CLASS,
    MENU_FOOT_CLASS,
    MENU_HEAD_CLASS,
    MENU_ICON_SIZE,
    MENU_ITEM_CLASS,
    MENU_SCROLL_CLASS,
    MENU_VALUE_CLASS,
    MENU_WIDE_CLASS,
    menuIconClass,
    type MenuPoint,
  } from "$lib/ui/menuSurface";
  import { viewportScrollbar } from "$lib/ui/scrollbar";

  interface Props {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    label?: string;
    side?: "top" | "bottom";
    align?: "start" | "center" | "end";
    matchTriggerWidth?: boolean;
    wide?: boolean;
    anchor?: MenuPoint | HTMLElement | null;
    passive?: boolean;
    triggerClass?: string;
    trigger?: Snippet;
    triggerChild?: Snippet<[Record<string, unknown>]>;
    header?: Snippet;
    footer?: Snippet;
    children: Snippet;
  }

  const {
    open,
    onOpenChange,
    label,
    side = "bottom",
    align = "start",
    matchTriggerWidth = false,
    wide = false,
    anchor = null,
    passive = false,
    triggerClass = "",
    trigger,
    triggerChild,
    header,
    footer,
    children,
  }: Props = $props();

  const atPoint = $derived(anchor !== null && !(anchor instanceof HTMLElement));

  const customAnchor = $derived(
    anchor instanceof HTMLElement
      ? anchor
      : anchor
        ? { getBoundingClientRect: () => new DOMRect(anchor.x, anchor.y, 0, 0) }
        : null,
  );

  const drill = provideMenuDrill();
  const head = provideMenuHead();

  $effect(() => {
    if (!open) drill.release();
  });

  $effect(() => () => drill.reset());
</script>

{#snippet body()}
  <div class={drill.current ? "hidden" : "contents"}>{@render children()}</div>
  {#each drill.levels as level, index (level)}
    <div class={index === drill.levels.length - 1 ? "contents" : "hidden"}>{@render level.children()}</div>
  {/each}
{/snippet}

<MenuScrim open={open && !passive} onDismiss={() => onOpenChange(false)} />

<DropdownMenu.Root {open} {onOpenChange} onOpenChangeComplete={(next) => !next && drill.reset()}>
  {#if triggerChild}
    <DropdownMenu.Trigger onmousedown={holdFocus} oncontextmenu={(event) => event.preventDefault()}>
      {#snippet child({ props })}
        {@render triggerChild(props)}
      {/snippet}
    </DropdownMenu.Trigger>
  {:else if !customAnchor}
    <DropdownMenu.Trigger
      onmousedown={holdFocus}
      oncontextmenu={(event) => event.preventDefault()}
      class={triggerClass}
      aria-label={label}
    >
      {@render trigger?.()}
    </DropdownMenu.Trigger>
  {/if}
  <DropdownMenu.Portal>
    <DropdownMenu.Content
      onOpenAutoFocus={focusFromKeyboard}
      onCloseAutoFocus={focusFromKeyboard}
      preventScroll={!passive}
      {side}
      {align}
      {customAnchor}
      sideOffset={atPoint ? 0 : 4}
      collisionPadding={layout.menuPadding}
      style={matchTriggerWidth ? "min-width: var(--bits-dropdown-menu-anchor-width)" : ""}
      class="{MENU_CONTENT_CLASS} {wide ? MENU_WIDE_CLASS : ''}"
    >
      {#if header}
        <div class={MENU_HEAD_CLASS}>{@render header()}</div>
      {/if}
      {#if drill.current}
        {const level = $derived(drill.current)}
        <div class={MENU_HEAD_CLASS}>
          <DropdownMenu.Item closeOnSelect={false} onSelect={() => drill.back()} class={MENU_ITEM_CLASS}>
            <ChevronLeft size={MENU_ICON_SIZE} class={menuIconClass()} />
            <span class="min-w-0 flex-1 truncate text-body-md text-on-surface-variant">{level.text}</span>
            {#if level.value()}
              <span class={MENU_VALUE_CLASS}>{level.value()}</span>
            {/if}
          </DropdownMenu.Item>
        </div>
      {/if}
      {#if head.search}
        <div class={MENU_HEAD_CLASS}>{@render head.search()}</div>
      {/if}
      <div data-menu-scroller class={MENU_SCROLL_CLASS} {@attach viewportScrollbar}>{@render body()}</div>
      {#if drill.current ? drill.current.footer : footer}
        {const pinned = $derived(drill.current ? drill.current.footer : footer)}
        <div class={MENU_FOOT_CLASS}>{@render pinned?.()}</div>
      {/if}
    </DropdownMenu.Content>
  </DropdownMenu.Portal>
</DropdownMenu.Root>
