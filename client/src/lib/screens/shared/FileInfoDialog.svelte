<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import { loadFileInfo, type FileInfo } from "$lib/services/fileInfo";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_STATE_CLASS } from "$lib/ui/CompactDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import InfoSections from "$lib/ui/InfoSections.svelte";
  import type { InfoSection } from "$lib/ui/infoSections";
  import { fileInfoSections } from "./fileInfoSections";

  interface Props {
    url: string;
    filename: string;
    facts?: InfoSection[];
    onDismiss: () => void;
  }

  const { url, filename, facts = [], onDismiss }: Props = $props();

  let info = $state<FileInfo | null | undefined>(undefined);

  const sections = $derived(info ? [...facts, ...fileInfoSections(info)] : []);

  $effect(() => {
    const target = url;
    let active = true;
    info = undefined;
    void loadFileInfo(target).then((found) => {
      if (active) info = found;
    });
    return () => {
      active = false;
    };
  });
</script>

<CompactDialog title={t("INFORMATION")} subtitle={filename} fileSubtitle {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  {#if !info}
    <EmptyState loading={info === undefined} text={t("FILE_INFO_UNAVAILABLE")} class={DIALOG_STATE_CLASS} />
  {:else}
    <InfoSections {sections} />
  {/if}
</CompactDialog>
