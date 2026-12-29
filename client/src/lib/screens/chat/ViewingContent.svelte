<script lang="ts">
  import type { Viewing } from "$lib/app/viewer.svelte";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import DatabaseObjectView from "$lib/screens/databases/DatabaseObjectView.svelte";
  import ProjectDiffView from "$lib/screens/project/ProjectDiffView.svelte";
  import RequestedPreview from "$lib/screens/shared/RequestedPreview.svelte";
  import { backend } from "$lib/services/backend.svelte";

  interface Props {
    viewing: Viewing;
    embedded?: boolean;
    onChange: (viewing: Viewing) => void;
    onClose: () => void;
  }

  const { viewing, embedded = false, onChange, onClose }: Props = $props();

  const rootOf = (project: string) =>
    chatListFor(backend.active)?.projects.find((item) => item.projectKey === project)?.path ?? null;
</script>

{#if viewing.kind === "preview"}
  <RequestedPreview
    request={viewing.request}
    {embedded}
    onChange={(request) => onChange({ kind: "preview", request })}
    {onClose}
  />
{:else if viewing.kind === "file"}
  {const file = $derived(viewing.file)}
  <ProjectDiffView projectKey={file.project} path={file.path} status={file.status} root={rootOf(file.project)} {embedded} {onClose} />
{:else}
  <DatabaseObjectView {...viewing.object} {embedded} {onClose} />
{/if}
