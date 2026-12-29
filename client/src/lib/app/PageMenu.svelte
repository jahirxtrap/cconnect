<script lang="ts">
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import Link2 from "@lucide/svelte/icons/link-2";
  import SquareDashedText from "@lucide/svelte/icons/square-dashed-text";
  import type { ReplyMark } from "$lib/data/replyTo";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import { copyText } from "$lib/platform/clipboard";
  import { EDITABLE, matches, selectableElement, selectableRoot, selectContents, selectedText, tightRange } from "$lib/platform/selection";
  import { speech } from "$lib/platform/speech.svelte";
  import { editIn } from "$lib/screens/chat/blocks/shownEdits";
  import { capture } from "$lib/screens/chat/capture.svelte";
  import { focusedChatTitle, replyInChat } from "$lib/screens/chat/mention";
  import { MENU_SPEECH, MENU_TEXT_ACTIONS, TEXT_ACTION_ICONS } from "$lib/ui/textActions";
  import ContextMenu from "$lib/ui/ContextMenu.svelte";
  import { openChosen } from "$lib/ui/linkOwner";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import { MENU_DIVIDER_CLASS } from "$lib/ui/menuSurface";

  interface PageTarget {
    region: Element;
    text: string;
    link: { element: HTMLElement; href: string } | null;
    reply: ReplyMark | null;
    range: Range | null;
    speechKey: string;
  }

  let menu = $state<ContextMenu<PageTarget> | null>(null);

  const linkOf = (element: Element) => {
    const linked = element.closest<HTMLElement>("a[href], button[data-shared]");
    const href = linked?.getAttribute("href") ?? linked?.dataset.shared;
    return linked && href ? { element: linked, href } : null;
  };

  const selectedIn = (region: Element) => {
    const selection = document.getSelection();
    if (!selection || selection.isCollapsed || selectableRoot(selection.anchorNode) !== region) return "";
    const text = selectedText();
    return text.trim() ? text : "";
  };

  const onMouseDown = (event: MouseEvent) => {
    if (event.button === 2 && event.shiftKey && !matches(event.target, EDITABLE)) event.preventDefault();
  };

  const hasText = (element: Element) => selectableElement(element) && !element.closest("button");

  const onContextMenu = (event: MouseEvent) => {
    if (isTouch || event.defaultPrevented || event.shiftKey || matches(event.target, EDITABLE)) return;
    const element = event.target as Element;
    const region = selectableRoot(element);
    if (!region || !element.closest("[data-chat-viewport]")) {
      if (!hasText(element)) event.preventDefault();
      return;
    }
    event.preventDefault();
    const text = selectedIn(region);
    const link = linkOf(element);
    const answered = element.closest<HTMLElement>("[data-reply]")?.dataset.reply;
    const selected = text ? document.getSelection() : null;
    const chosen = selected?.rangeCount ? tightRange(selected.getRangeAt(0)) : null;
    const reply = (chosen && editIn(chosen)) ?? (answered ? { id: answered, part: text } : null);
    const range = answered ? chosen : null;
    const speechKey = element.closest<HTMLElement>("[data-speech]")?.dataset.speech ?? MENU_SPEECH;
    if (text || link) menu?.show({ x: event.clientX, y: event.clientY }, { region, text, link, reply, range, speechKey });
  };
</script>

<svelte:window onmousedown={onMouseDown} oncontextmenu={onContextMenu} />

<ContextMenu bind:this={menu}>
  {#snippet children({ region, text, link, reply, range, speechKey }: PageTarget)}
    {#if link}
      <MenuItem icon={ExternalLink} text={t("OPEN")} onclick={() => openChosen(link.element)} />
      <MenuItem icon={Link2} text={t("COPY_LINK")} onclick={() => void copyText(link.href)} />
    {/if}
    {#if link && text}
      <div class={MENU_DIVIDER_CLASS}></div>
    {/if}
    {#if text}
      {#each MENU_TEXT_ACTIONS as action (action)}
        {const icon = $derived(TEXT_ACTION_ICONS[action])}
        {#if action === "reply" && reply}
          <MenuItem {icon} text={t("REPLY_SELECTION")} onclick={() => replyInChat(reply.id, reply.part)} />
        {:else if action === "speak" && speech.available}
          <MenuItem {icon} text={t("SPEECH_LISTEN_SELECTION")} onclick={() => speech.speakText(speechKey, text)} />
        {:else if action === "capture" && range}
          <MenuItem
            {icon}
            text={t("CAPTURE_SELECTION")}
            onclick={() => capture.openSelection(range, focusedChatTitle() ?? t("APP_NAME"))}
          />
        {:else if action === "copy"}
          <MenuItem {icon} text={t("COPY")} onclick={() => void copyText(text)} />
        {/if}
      {/each}
      <MenuItem icon={SquareDashedText} text={t("SELECT_ALL")} onclick={() => selectContents(region)} />
    {/if}
  {/snippet}
</ContextMenu>
