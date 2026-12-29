<script lang="ts">
  import { untrack } from "svelte";
  import { formatDays } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import type { SettingsPatch, SettingsSnapshot } from "$lib/services/settingsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";

  interface Props {
    snapshot: SettingsSnapshot;
    onConfirm: (patch: SettingsPatch) => void;
    onDismiss: () => void;
  }

  const { snapshot, onConfirm, onDismiss }: Props = $props();

  let chosen = $state(untrack(() => String(snapshot.tempDays)));

  const options = $derived(snapshot.tempDayChoices.map((count) => ({ value: String(count), label: formatDays(count) })));
</script>

<CompactDialog title={t("SHARED")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm({ tempDays: Number(chosen) })}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-1.5">
    <SelectField label={t("TEMP_DEFAULT")} selected={chosen} {options} onSelect={(value) => (chosen = value)} />
    <p class="text-body-sm text-on-surface-variant">{t("TEMP_DEFAULT_HINT")}</p>
  </div>
</CompactDialog>
