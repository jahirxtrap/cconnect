<script lang="ts">
  import { untrack } from "svelte";
  import { projectLabel, type ProjectInfo } from "$lib/data/models";
  import { t } from "$lib/i18n/index.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import PromptDialog from "./PromptDialog.svelte";

  interface Props {
    projects: ProjectInfo[];
    prompts: Record<string, string>;
    initialProject: string;
    locked: boolean;
    onSave: (project: string, text: string) => void;
    onDismiss: () => void;
  }

  const { projects, prompts, initialProject, locked, onSave, onDismiss }: Props = $props();

  let project = $state(untrack(() => initialProject));

  const options = $derived(
    projects.map((item) => ({ value: item.projectKey, label: projectLabel(item) })),
  );
</script>

<PromptDialog
  title={t("PROJECT_PROMPT")}
  summary={t("PROJECT_PROMPT_SUMMARY")}
  initial={prompts[project] ?? ""}
  subject={project}
  onConfirm={(text) => onSave(project, text)}
  {onDismiss}
>
  {#snippet lead()}
    <SelectField label={t("PROJECT")} selected={project} {options} enabled={!locked} onSelect={(value) => (project = value)} />
  {/snippet}
</PromptDialog>
