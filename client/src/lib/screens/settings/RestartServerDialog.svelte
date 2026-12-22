<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";

  interface Props {
    text?: string;
    onConfirm: () => void;
    onDismiss: () => void;
  }

  const { text, onConfirm, onDismiss }: Props = $props();
</script>

<ConfirmDialog
  title={t("RESTART_SERVER")}
  text={text ?? t("RESTART_SERVER_CONFIRM")}
  confirmLabel={t("RESTART")}
  danger
  {onConfirm}
  {onDismiss}
/>
