<script lang="ts">
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";
  import { companionBarOptions } from "./settingsValues";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();
</script>

<CompactDialog title={t("COMPANION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    <SelectField
      label={t("COMPANION_BAR")}
      selected={settings.companionBarSide}
      options={companionBarOptions()}
      onSelect={(value) => (settings.companionBarSide = value === "left" ? "left" : "right")}
    />
    <SwitchRow
      class="-mt-2"
      title={t("COMPANION_SCROLLBARS")}
      summary={t("COMPANION_SCROLLBARS_DESC")}
      checked={settings.companionScrollbars}
      onChange={(value) => (settings.companionScrollbars = value)}
    />
  </div>
</CompactDialog>
