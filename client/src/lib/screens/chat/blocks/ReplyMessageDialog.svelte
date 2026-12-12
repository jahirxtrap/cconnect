<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import Copy from "@lucide/svelte/icons/copy";
  import { openFilePreview } from "$lib/app/filePreview";
  import type { ChatMessage } from "$lib/data/chatModels";
  import { replyTime } from "$lib/data/replyTo";
  import { shellRunOf } from "$lib/data/shellPrompt";
  import { userContent } from "$lib/data/userContent";
  import { t } from "$lib/i18n/index.svelte";
  import { withoutBlocks } from "$lib/markdown/render";
  import { contextServer } from "$lib/services/serverContext";
  import Button from "$lib/ui/Button.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import { CopyFeedback } from "$lib/ui/copyFeedback.svelte";
  import MarkdownText from "$lib/ui/MarkdownText.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import UserText from "./UserText.svelte";

  interface Props {
    message: ChatMessage;
    onSeek: () => void;
    onDismiss: () => void;
  }

  const { message, onSeek, onDismiss }: Props = $props();

  const server = contextServer();
  const feedback = new CopyFeedback();

  const mine = $derived(message.role === "user");
  const content = $derived(mine ? userContent(message, server()) : null);
  const body = $derived(content?.body ?? message.text);
  const shell = $derived(message.shell ?? shellRunOf(body));
  const prompt = $derived(shell?.command ?? body);
</script>

<CompactDialog
  title={t(mine ? "YOU" : "CLAUDE")}
  subtitle={message.timestamp === null ? null : replyTime(message.timestamp)}
  {onDismiss}
>
  {#snippet titleTrailing()}
    <TooltipIconButton
      label={t("COPY")}
      active={feedback.copied}
      onclick={() => feedback.copy(mine ? prompt : withoutBlocks(body))}
    >
      {#if feedback.copied}
        <Check />
      {:else}
        <Copy />
      {/if}
    </TooltipIconButton>
  {/snippet}
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
    <Button onclick={onSeek}>{t("SCROLL_TO_MESSAGE")}</Button>
  {/snippet}
  <CardPanel dense>
    {#if content}
      <p class="selectable text-body-md wrap-anywhere whitespace-pre-wrap">
        {#if shell}{prompt}{:else}<UserText
            runs={content.runs}
            onOpen={(url, name) => openFilePreview({ url, name, onDelete: null })}
          />{/if}
      </p>
    {:else}
      <MarkdownText text={body} class="selectable" />
    {/if}
  </CardPanel>
</CompactDialog>
