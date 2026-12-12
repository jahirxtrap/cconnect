<script lang="ts">
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "./Button.svelte";
  import CompactDialog from "./CompactDialog.svelte";
  import ConfirmDialog from "./ConfirmDialog.svelte";
</script>

{#if transfers.closing}
  <ConfirmDialog
    title={t("CLOSE")}
    text={t("TRANSFERS_CLOSE_CONFIRM")}
    confirmLabel={t("CLOSE")}
    danger
    onConfirm={() => {
      transfers.closing = false;
      transfers.dismiss();
    }}
    onDismiss={() => (transfers.closing = false)}
  />
{/if}

{#if transfers.gone}
  <CompactDialog
    title={t("SAVED_FILE_GONE")}
    description={t("SAVED_FILE_GONE_TEXT", transfers.gone)}
    onDismiss={() => (transfers.gone = null)}
  >
    {#snippet buttons()}
      <Button onclick={() => (transfers.gone = null)}>{t("ACCEPT")}</Button>
    {/snippet}
  </CompactDialog>
{/if}
