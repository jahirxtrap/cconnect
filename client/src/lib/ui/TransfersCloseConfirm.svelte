<script lang="ts">
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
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
