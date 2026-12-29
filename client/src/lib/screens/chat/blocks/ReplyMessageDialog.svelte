<script lang="ts">
  import { openFilePreview } from "$lib/app/filePreview";
  import type { ChatMessage } from "$lib/data/chatModels";
  import { textOfLines } from "$lib/data/diffLines";
  import { fileNameOf } from "$lib/data/paths";
  import { replyTime } from "$lib/data/replyTo";
  import { shellRunOf } from "$lib/data/shellPrompt";
  import { userContent } from "$lib/data/userContent";
  import { t } from "$lib/i18n/index.svelte";
  import { withoutBlocks } from "$lib/markdown/render";
  import { contextServer } from "$lib/services/serverContext";
  import Button from "$lib/ui/Button.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import CopyButton from "$lib/ui/CopyButton.svelte";
  import DiffView from "$lib/ui/DiffView.svelte";
  import MarkdownText from "$lib/ui/MarkdownText.svelte";
  import UserText from "./UserText.svelte";

  interface Props {
    message: ChatMessage;
    onSeek: () => void;
    onDismiss: () => void;
  }

  const { message, onSeek, onDismiss }: Props = $props();

  const server = contextServer();

  const mine = $derived(message.role === "user");
  const content = $derived(mine ? userContent(message, server()) : null);
  const body = $derived(content?.body ?? message.text);
  const shell = $derived(message.shell ?? shellRunOf(body));
  const prompt = $derived(shell?.command ?? body);
  const copied = $derived(message.diffLines ? textOfLines(message.diffLines) : mine ? prompt : withoutBlocks(body));
</script>

<CompactDialog
  title={message.path ? fileNameOf(message.path) : t(mine ? "YOU" : "CLAUDE")}
  subtitle={message.timestamp === null ? null : replyTime(message.timestamp)}
  {onDismiss}
>
  {#snippet titleTrailing()}
    <CopyButton copy={copied} />
  {/snippet}
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
    <Button onclick={onSeek}>{t("SCROLL_TO_MESSAGE")}</Button>
  {/snippet}
  {#if message.diffLines}
    <DiffView diffLines={message.diffLines} class="selectable" />
  {:else}
    <CardPanel dense>
      {#if content}
        <p class="selectable text-body-md wrap-anywhere whitespace-pre-wrap">
          <UserText
            runs={shell ? [{ kind: "text", text: prompt }] : content.runs}
            onOpen={(url, name) => openFilePreview({ url, name, onDelete: null })}
          />
        </p>
      {:else}
        <MarkdownText text={body} class="selectable" />
      {/if}
    </CardPanel>
  {/if}
</CompactDialog>
