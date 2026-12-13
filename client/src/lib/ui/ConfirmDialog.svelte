<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "./Button.svelte";
  import CompactDialog from "./CompactDialog.svelte";
  import SecurityKeyDialog from "./SecurityKeyDialog.svelte";

  interface Props {
    title: string;
    text: string;
    confirmLabel: string;
    dismissLabel?: string;
    onConfirm: () => void;
    onDismiss: () => void;
    danger?: boolean;
    gate?: KeyGate | null;
    children?: Snippet;
  }

  const { title, text, confirmLabel, dismissLabel, onConfirm, onDismiss, danger = false, gate = null, children }: Props = $props();

  const asksKey = untrack(() => gate?.needsKey() ?? false);
</script>

{#if asksKey && gate}
  <SecurityKeyDialog
    {title}
    {text}
    {danger}
    confirmText={confirmLabel}
    onConfirm={(key) => {
      gate.offer(key);
      onConfirm();
    }}
    {onDismiss}
  />
{:else}
  <CompactDialog {title} description={text} {onDismiss}>
    {#snippet buttons()}
      <Button onclick={onDismiss} variant="outlined">{dismissLabel ?? t("CANCEL")}</Button>
      <Button onclick={onConfirm} variant={danger ? "destructive" : "filled"}>{confirmLabel}</Button>
    {/snippet}
    {#if children}
      {@render children()}
    {/if}
  </CompactDialog>
{/if}
