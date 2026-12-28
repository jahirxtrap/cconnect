<script lang="ts">
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import { DropdownMenu } from "bits-ui";
  import type { Snippet } from "svelte";
  import { isTouch } from "$lib/platform";
  import { layout } from "$lib/platform/layout.svelte";
  import type { IconSource } from "./icons";
  import { menuDrill } from "./menuDrill.svelte";
  import { provideMenuHead } from "./menuHead.svelte";
  import {
    MENU_FOOT_CLASS,
    MENU_HEAD_CLASS,
    MENU_ICON_SIZE,
    MENU_ITEM_CLASS,
    MENU_PADDING,
    MENU_SCROLL_CLASS,
    MENU_VALUE_CLASS,
    SUBMENU_CONTENT_CLASS,
    menuIconClass,
  } from "./menuSurface";
  import { returnFocus } from "./keepFocus";
  import { viewportScrollbar } from "./scrollbar";

  interface Props {
    text: string;
    heading?: string;
    value?: string;
    icon?: IconSource;
    enabled?: boolean;
    leading?: Snippet;
    footer?: Snippet;
    children: Snippet;
  }

  const { text, heading, value, icon: IconComponent, enabled = true, leading, footer, children }: Props = $props();

  const drill = isTouch ? menuDrill() : undefined;
  const head = drill ? undefined : provideMenuHead();
</script>

{#snippet face()}
  {#if IconComponent}
    <IconComponent size={MENU_ICON_SIZE} class={menuIconClass()} />
  {/if}
  {@render leading?.()}
  <span class="min-w-0 flex-1 truncate text-body-md">{text}</span>
  {#if value}
    <span class={MENU_VALUE_CLASS}>{value}</span>
  {/if}
  <ChevronRight size={MENU_ICON_SIZE} class={menuIconClass()} />
{/snippet}

{#if !enabled}
  <DropdownMenu.Item disabled closeOnSelect={false} class="{MENU_ITEM_CLASS} data-disabled:cursor-default data-disabled:opacity-40">
    {@render face()}
  </DropdownMenu.Item>
{:else if drill}
  <DropdownMenu.Item
    closeOnSelect={false}
    onSelect={() => drill.open(heading ?? text, children, footer, () => value)}
    onfocusin={returnFocus}
    class={MENU_ITEM_CLASS}
  >
    {@render face()}
  </DropdownMenu.Item>
{:else}
  <DropdownMenu.Sub>
    <DropdownMenu.SubTrigger onfocusin={returnFocus} class={MENU_ITEM_CLASS}>
      {@render face()}
    </DropdownMenu.SubTrigger>
    <DropdownMenu.Portal>
      <DropdownMenu.SubContent
        strategy="fixed"
        align="start"
        sideOffset={4}
        alignOffset={-MENU_PADDING}
        collisionPadding={layout.menuPadding}
        avoidCollisions={true}
        class={SUBMENU_CONTENT_CLASS}
      >
        {#if head?.search}
          <div class={MENU_HEAD_CLASS}>{@render head.search()}</div>
        {/if}
        <div data-menu-scroller class={MENU_SCROLL_CLASS} {@attach viewportScrollbar}>{@render children()}</div>
        {#if footer}
          <div class={MENU_FOOT_CLASS}>{@render footer()}</div>
        {/if}
      </DropdownMenu.SubContent>
    </DropdownMenu.Portal>
  </DropdownMenu.Sub>
{/if}
