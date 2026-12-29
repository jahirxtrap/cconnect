<script lang="ts">
  import { projectLabel, type ProjectInfo, type SessionInfo } from "$lib/data/models";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import PathField from "$lib/ui/PathField.svelte";

  interface Props {
    session: SessionInfo;
    projects: ProjectInfo[];
    preset?: string | null;
    onConfirm: (cwd: string) => void;
    onDismiss: () => void;
  }

  const { session, projects, preset = null, onConfirm, onDismiss }: Props = $props();

  let custom = $state("");

  const target = $derived(preset ?? custom.trim());
  const targetName = $derived.by(() => {
    if (!preset) return "";
    const found = projects.find((item) => item.path === preset);
    return found ? projectLabel(found) : preset;
  });
</script>

<CompactDialog title={t("MOVE_TO_PROJECT")} description={preset ? targetName : null} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm(target)} enabled={!!target && target !== session.path}>
      {t("MOVE")}
    </Button>
  {/snippet}
  <div class="flex flex-col gap-2.5">
    {#if !preset}
      <PathField value={custom} onChange={(value) => (custom = value)} label={t("MOVE_PROJECT_PATH")} autofocus />
    {/if}
    <p class="text-body-sm text-on-surface-variant">{t("MOVE_PROJECT_HINT")}</p>
  </div>
</CompactDialog>
