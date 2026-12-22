<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";

  interface Props {
    onConfirm: () => void;
    onDismiss: () => void;
  }

  const { onConfirm, onDismiss }: Props = $props();
</script>

<ConfirmDialog
  title={t("CLOSE")}
  text={t("PERSISTENT_CLOSE_CONFIRM")}
  confirmLabel={t("CLOSE")}
  danger
  onConfirm={() => {
    onConfirm();
    onDismiss();
  }}
  {onDismiss}
/>
