<script lang="ts">
  import type { BackgroundTask } from "$lib/data/chatModels";
  import { joined } from "$lib/data/format";
  import ModInline from "$lib/screens/mods/ModInline.svelte";
  import type { ModSurface } from "$lib/screens/mods/modSurface.svelte";
  import MenuWords from "$lib/ui/MenuWords.svelte";
  import { taskLabel, taskStat } from "./backgroundTask";

  interface Props {
    mods: ModSurface;
    agentId: string;
    task: BackgroundTask;
  }

  const { mods, agentId, task }: Props = $props();

  const labelIn = (shown: Record<string, unknown>): string =>
    typeof shown.label === "string" && shown.label.trim() && shown.isHidden !== true ? shown.label : taskLabel(task);
</script>

{#snippet own(shown: Record<string, unknown>)}
  <div class="flex min-w-0">
    <MenuWords text={labelIn(shown)} description={taskStat(task)} />
  </div>
{/snippet}

{#snippet line(shown: Record<string, unknown>)}{joined(labelIn(shown), taskStat(task))}{/snippet}

<ModInline
  {mods}
  component="AgentRow"
  instanceId={agentId}
  props={{ tokenCount: task.tokens ?? 0 }}
  engine={own}
  {line}
  eager
  class="flex-1"
/>
