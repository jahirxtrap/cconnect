<script lang="ts">
  import Hourglass from "@lucide/svelte/icons/hourglass";
  import type { BackgroundTask } from "$lib/data/chatModels";
  import { BACKGROUND_ACTIVITY } from "$lib/data/models";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { taskLabel, taskStat } from "../backgroundTask";
  import Collapsible from "./Collapsible.svelte";

  interface Props {
    tasks: BackgroundTask[];
    expanded: boolean;
    onToggle: () => void;
    onSeek: (task: BackgroundTask) => void;
  }

  const { tasks, expanded, onToggle, onSeek }: Props = $props();
</script>

<Collapsible
  label={t("STATUS_WAITING")}
  icon={Hourglass}
  preview={tasks.length ? plural("BACKGROUND_TASKS_COUNT", tasks.length) : null}
  previewOpen
  labelOnly={!tasks.length}
  running={BACKGROUND_ACTIVITY}
  {expanded}
  {onToggle}
>
  <div class="flex flex-col gap-(--chat-gap-xs)">
    {#each tasks as task (task.id)}
      <Collapsible
        label={taskLabel(task)}
        icon={Hourglass}
        stat={taskStat(task) || null}
        tone="quiet"
        running={BACKGROUND_ACTIVITY}
        onOpen={() => onSeek(task)}
      />
    {/each}
  </div>
</Collapsible>
