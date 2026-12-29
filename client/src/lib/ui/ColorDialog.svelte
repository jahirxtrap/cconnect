<script lang="ts">
  import { untrack } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "./Button.svelte";
  import CompactDialog from "./CompactDialog.svelte";
  import { SWATCH_GRID_CLASS } from "./swatch";
  import Swatch from "./Swatch.svelte";

  export interface ColorOption {
    value: string;
    color: string;
    label: string;
  }

  interface Props {
    title: string;
    options: ColorOption[];
    selected: string | null;
    onSelect: (value: string | null) => void;
    onDismiss: () => void;
  }

  const { title, options, selected, onSelect, onDismiss }: Props = $props();

  let picked = $state<string | null>(untrack(() => selected || null));
</script>

<CompactDialog {title} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button
      onclick={() => {
        onSelect(picked);
        onDismiss();
      }}>{t("SAVE")}</Button
    >
  {/snippet}
  <div class={SWATCH_GRID_CLASS}>
    <Swatch label={t("COLOR_NONE")} selected={picked === null} onclick={() => (picked = null)} />
    {#each options as option (option.value)}
      <Swatch
        label={option.label}
        color={option.color}
        selected={picked === option.value}
        onclick={() => (picked = option.value)}
      />
    {/each}
  </div>
</CompactDialog>
