<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import Button from "./Button.svelte";
  import CompactDialog from "./CompactDialog.svelte";
  import ErrorText from "./ErrorText.svelte";
  import InputField from "./InputField.svelte";

  interface Props {
    title?: string;
    text?: string | null;
    danger?: boolean;
    rejected?: boolean;
    confirmText?: string;
    onConfirm: (key: string) => void;
    onForget?: (() => void) | null;
    onDismiss: () => void;
  }

  const { title, text = null, danger = false, rejected = false, confirmText, onConfirm, onForget = null, onDismiss }: Props = $props();

  let key = $state("");
</script>

<CompactDialog title={title ?? t("SECURITY_KEY")} description={text} {onDismiss}>
  {#snippet buttons()}
    {#if onForget}
      <Button onclick={onForget} variant="danger">{t("SECURITY_KEY_FORGET")}</Button>
    {/if}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm(key.trim())} enabled={!!key.trim()} variant={danger ? "destructive" : "filled"}>
      {confirmText ?? t("UNLOCK")}
    </Button>
  {/snippet}
  <div class="flex flex-col gap-2">
    <InputField value={key} oninput={(value) => (key = value)} label={t("SECURITY_KEY")} singleLine secret />
    {#if rejected}
      <ErrorText text={t("SECURITY_KEY_REJECTED")} />
    {/if}
  </div>
</CompactDialog>
