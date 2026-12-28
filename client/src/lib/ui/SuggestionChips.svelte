<script lang="ts">
  import CornerDownRight from "@lucide/svelte/icons/corner-down-right";
  import PenLine from "@lucide/svelte/icons/pen-line";
  import { t } from "$lib/i18n/index.svelte";
  import type { SuggestionItem, SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { copyText } from "$lib/platform/clipboard";
  import { speech } from "$lib/platform/speech.svelte";
  import { replyInChat } from "$lib/screens/chat/mention";
  import { MENU_SPEECH, MENU_TEXT_ACTIONS, TEXT_ACTION_ICONS } from "$lib/ui/textActions";
  import { OUTLINE_CLASS } from "./Button.svelte";
  import ContextMenu from "./ContextMenu.svelte";
  import MenuItem from "./MenuItem.svelte";
  import { menuPointOf } from "./menuSurface";

  interface Props {
    items: SuggestionItem[];
    onSelect?: SuggestionPicker | null;
    class?: string;
  }

  const { items, onSelect = null, class: className = "" }: Props = $props();

  let menu = $state<ContextMenu<{ item: SuggestionItem; reply: string | null }> | null>(null);

  const openMenu = (event: MouseEvent, item: SuggestionItem) => {
    const at = menuPointOf(event);
    if (!at) return;
    event.preventDefault();
    const reply = (event.currentTarget as HTMLElement).closest<HTMLElement>("[data-reply]")?.dataset.reply ?? null;
    menu?.show(at, { item, reply });
  };
</script>

<div class="flex w-full flex-wrap gap-(--chat-gap-sm) {className}">
  {#each items as item, index (index)}
    {const off = $derived(!onSelect || (item.mode === "send" && !onSelect.sends))}
    <button
      type="button"
      data-suggestion={item.text}
      aria-disabled={off}
      onclick={() => !off && onSelect?.pick(item)}
      oncontextmenu={(event) => openMenu(event, item)}
      class="inline-flex max-w-full items-center gap-1.5 rounded-xl {OUTLINE_CLASS} px-3 py-(--chat-pad-sm) text-left text-body-sm transition-colors select-none {off
        ? 'cursor-default text-on-surface-variant'
        : 'cursor-pointer hover:bg-hover'}"
    >
      {#if item.mode === "draft"}
        <PenLine size={14} class="shrink-0 {off ? 'text-on-surface-variant' : 'text-accent'}" />
      {:else}
        <CornerDownRight size={14} class="shrink-0 {off ? 'text-on-surface-variant' : 'text-accent'}" />
      {/if}
      <span class="min-w-0">{item.text}</span>
    </button>
  {/each}
</div>

<ContextMenu bind:this={menu}>
  {#snippet children({ item, reply }: { item: SuggestionItem; reply: string | null })}
    {#each MENU_TEXT_ACTIONS as action (action)}
      {const icon = $derived(TEXT_ACTION_ICONS[action])}
      {#if action === "reply" && reply}
        <MenuItem {icon} text={t("REPLY")} onclick={() => replyInChat(reply, item.text)} />
      {:else if action === "speak" && speech.available}
        <MenuItem {icon} text={t("SPEECH_LISTEN")} onclick={() => speech.speakText(MENU_SPEECH, item.text)} />
      {:else if action === "copy"}
        <MenuItem {icon} text={t("COPY")} onclick={() => void copyText(item.text)} />
      {/if}
    {/each}
    {#if onSelect && item.mode === "send"}
      <MenuItem icon={PenLine} text={t("EDIT")} onclick={() => onSelect.pick({ ...item, mode: "draft" })} />
    {/if}
  {/snippet}
</ContextMenu>
