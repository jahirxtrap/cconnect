<script lang="ts" generics="Tab extends string">
  import type { Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_PAGE_CLASS } from "$lib/ui/CompactDialog.svelte";
  import SegmentedButtons from "$lib/ui/SegmentedButtons.svelte";
  import TabPager, { TAB_PAGE_CLASS } from "$lib/ui/TabPager.svelte";

  interface Props {
    title: string;
    tabs: readonly Tab[];
    labelOf: (tab: Tab) => string;
    tab: Tab;
    customized: boolean;
    onReset: () => void;
    onSave: () => void;
    onDismiss: () => void;
    page: Snippet<[Tab]>;
  }

  let { title, tabs, labelOf, tab = $bindable(), customized, onReset, onSave, onDismiss, page }: Props = $props();

  const selected = $derived(tabs.indexOf(tab));
  const pick = (index: number) => (tab = tabs[index]);
</script>

<CompactDialog {title} {onDismiss} paged>
  {#snippet header()}
    <SegmentedButtons options={tabs.map(labelOf)} {selected} onSelect={pick} fill />
  {/snippet}
  {#snippet buttons()}
    <Button onclick={onReset} enabled={customized} variant="outlined">{t("RESET")}</Button>
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={onSave}>{t("SAVE")}</Button>
  {/snippet}
  <TabPager {selected} onSelect={pick} class="min-h-0">
    {#each tabs as value (value)}
      <div class="{TAB_PAGE_CLASS} {DIALOG_PAGE_CLASS}">{@render page(value)}</div>
    {/each}
  </TabPager>
</CompactDialog>
