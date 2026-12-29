<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import { optionLabel, type LabeledOption } from "$lib/services/capabilitiesApi";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import KeyGateDialog from "$lib/ui/KeyGateDialog.svelte";
  import type { PermissionChange } from "./permissionChange.svelte";

  interface Props {
    change: PermissionChange;
    modes: LabeledOption[] | undefined;
  }

  const { change, modes }: Props = $props();
</script>

{#if change.confirming}
  {const { mode, warning } = $derived(change.confirming)}
  <ConfirmDialog
    title={optionLabel(modes, mode)}
    text={t(warning)}
    confirmLabel={t("CONFIRM")}
    danger
    gate={change.gate}
    onConfirm={() => void change.confirm()}
    onDismiss={() => (change.confirming = null)}
  />
{/if}

<KeyGateDialog gate={change.gate} />
