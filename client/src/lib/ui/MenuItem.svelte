<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import { DropdownMenu } from "bits-ui";
  import { untrack, type Snippet } from "svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { shortcuts } from "$lib/platform/shortcuts.svelte";
  import type { IconSource } from "./icons";
  import { holdFocus, returnFocus } from "./keepFocus";
  import { revealRow } from "./menuReveal";
  import { MENU_ICON_SIZE, MENU_ITEM_CLASS, MENU_VALUE_CLASS, menuIconClass } from "./menuSurface";
  import MenuWords from "./MenuWords.svelte";
  import SwitchTrack from "./SwitchTrack.svelte";

  interface Props {
    text: string;
    description?: string;
    shortcut?: string;
    icon?: IconSource;
    danger?: boolean;
    onclick?: () => void;
    selected?: boolean;
    checked?: boolean;
    enabled?: boolean;
    needsServer?: boolean;
    closeOnSelect?: boolean;
    textClass?: string;
    words?: Snippet;
    leading?: Snippet;
    trailing?: Snippet;
  }

  const {
    text,
    description = "",
    shortcut,
    icon: IconComponent,
    danger = false,
    onclick,
    selected = false,
    checked,
    enabled = true,
    needsServer = false,
    closeOnSelect = checked === undefined,
    textClass = "",
    words,
    leading,
    trailing,
  }: Props = $props();

  let row = $state<HTMLElement | null>(null);

  const hint = $derived(shortcut ? shortcuts.hint(shortcut) : "");

  $effect(() => {
    if (row && untrack(() => selected)) return revealRow(row);
  });
</script>

<DropdownMenu.Item
  bind:ref={row}
  disabled={!enabled || !serverStatus.allows(needsServer)}
  aria-keyshortcuts={shortcut ? shortcuts.aria(shortcut) : undefined}
  role={checked === undefined ? "menuitem" : "menuitemcheckbox"}
  aria-checked={checked}
  {closeOnSelect}
  onSelect={onclick}
  onmousedown={holdFocus}
  onfocusin={returnFocus}
  class="{MENU_ITEM_CLASS} {danger ? 'text-red' : ''} data-disabled:cursor-default data-disabled:opacity-40"
>
  {#if IconComponent}
    <IconComponent size={MENU_ICON_SIZE} class={menuIconClass(danger)} />
  {/if}
  {@render leading?.()}
  {#if words}
    {@render words()}
  {:else}
    <MenuWords {text} {description} {textClass} />
  {/if}
  {#if selected}
    <Check size={MENU_ICON_SIZE} class="shrink-0 text-accent" />
  {/if}
  {#if hint}
    <span class={MENU_VALUE_CLASS}>{hint}</span>
  {/if}
  {@render trailing?.()}
  {#if checked !== undefined}
    <SwitchTrack {checked} />
  {/if}
</DropdownMenu.Item>
