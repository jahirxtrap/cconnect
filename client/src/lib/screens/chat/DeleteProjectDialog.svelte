<script lang="ts">
  import { projectLabel, type ProjectInfo } from "$lib/data/models";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Props {
    project: ProjectInfo;
    removableChats: boolean;
    onDelete: (withChats: boolean) => Promise<string | null>;
    onDismiss: () => void;
  }

  const { project, removableChats, onDelete, onDismiss }: Props = $props();

  let chosen = $state(false);
  let failure = $state<string | null>(null);
  let deleting = $state(false);

  const withChats = $derived(removableChats && chosen);

  const remove = async () => {
    failure = null;
    deleting = true;
    failure = await onDelete(withChats);
    deleting = false;
    if (failure === null) onDismiss();
  };
</script>

<CompactDialog title={t("DELETE")} description={t("DELETE_PROJECT_CONFIRM", projectLabel(project))} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void remove()} variant={withChats ? "destructive" : "filled"} enabled={!deleting} needsServer>
      {t("DELETE")}
    </Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    {#if removableChats}
      <SwitchRow
        title={t("DELETE_PROJECT_CHATS")}
        summary={t("DELETE_PROJECT_CHATS_HINT")}
        checked={chosen}
        onChange={(checked) => (chosen = checked)}
      />
    {/if}
    {#if failure}
      <ErrorText text={failure} />
    {/if}
  </div>
</CompactDialog>
