<script lang="ts">
  import { untrack } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { RETENTION_FOREVER_DAYS, type SettingsPatch, type SettingsSnapshot } from "$lib/services/settingsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Props {
    snapshot: SettingsSnapshot;
    onConfirm: (patch: SettingsPatch) => void;
    onDismiss: () => void;
  }

  const { snapshot, onConfirm, onDismiss }: Props = $props();

  let trashEnabled = $state(untrack(() => snapshot.trashEnabled));
  let never = $state(untrack(() => snapshot.retentionDays >= RETENTION_FOREVER_DAYS));
  let days = $state(untrack(() => (never ? "30" : String(snapshot.retentionDays))));

  const { retentionMin, retentionMax } = $derived(snapshot);
  const parsed = $derived(Number(days));
  const valid = $derived(
    never || (/^\d+$/.test(days.trim()) && parsed >= retentionMin && parsed <= retentionMax),
  );
  const error = $derived(
    days.trim() === "" || valid ? null : t("RETENTION_DAYS_ERROR", retentionMin, retentionMax),
  );
</script>

<CompactDialog title={t("CHATS")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button enabled={valid} onclick={() => onConfirm({ trashEnabled, retentionDays: never ? retentionMax : parsed })}>
      {t("SAVE")}
    </Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    <SwitchRow
      title={t("TRASH")}
      summary={t("TRASH_HINT")}
      checked={trashEnabled}
      onChange={(checked) => (trashEnabled = checked)}
    />
    <SwitchRow
      class="-mt-2"
      title={t("RETENTION_NEVER")}
      summary={t("RETENTION_NEVER_DESC")}
      checked={never}
      onChange={(checked) => (never = checked)}
    />
    {#if !never}
      <div class="flex flex-col gap-1.5">
        <InputField
          label={t("RETENTION_DAYS")}
          value={days}
          integer
          singleLine
          {error}
          oninput={(value) => (days = value)}
        />
        <p class="text-body-sm text-on-surface-variant">{t("RETENTION_DAYS_HINT")}</p>
      </div>
    {/if}
  </div>
</CompactDialog>
