<script lang="ts">
  import { untrack } from "svelte";
  import { formatDays } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";

  interface Props {
    days: number;
    choices: number[];
    onConfirm: (days: number) => void;
    onDismiss: () => void;
  }

  const { days, choices, onConfirm, onDismiss }: Props = $props();

  let chosen = $state(untrack(() => String(days)));

  const options = $derived(choices.map((count) => ({ value: String(count), label: formatDays(count) })));
</script>

<CompactDialog title={t("SHARED")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm(Number(chosen))}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-1.5">
    <SelectField label={t("TEMP_DEFAULT")} selected={chosen} {options} onSelect={(value) => (chosen = value)} />
    <p class="text-body-sm text-on-surface-variant">{t("TEMP_DEFAULT_HINT")}</p>
  </div>
</CompactDialog>
