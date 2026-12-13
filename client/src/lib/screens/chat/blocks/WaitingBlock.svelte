<script lang="ts">
  import Hourglass from "@lucide/svelte/icons/hourglass";
  import type { BackgroundTask } from "$lib/data/chatModels";
  import { BACKGROUND_ACTIVITY } from "$lib/data/models";
  import { plural, t } from "$lib/i18n/index.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import { MENU_ICON_SIZE } from "$lib/ui/menuSurface";
  import { runningTone } from "../activityLook";
  import { taskLabel, taskStat } from "../backgroundTask";
  import Collapsible from "./Collapsible.svelte";

  interface Props {
    tasks: BackgroundTask[];
    expanded: boolean;
    onToggle: () => void;
  }

  const { tasks, expanded, onToggle }: Props = $props();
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
  <ul class="flex flex-col gap-1">
    {#each tasks as task (task.id)}
      {@const stat = taskStat(task)}
      <li class="flex min-h-7 items-center gap-2 text-body-md">
        <StatusDot box={MENU_ICON_SIZE} loading spinnerClass={runningTone(BACKGROUND_ACTIVITY)} />
        <span class="min-w-0 flex-1 truncate text-on-surface-variant">{taskLabel(task)}</span>
        {#if stat}
          <span class="shrink-0 text-caption text-faint tabular-nums">{stat}</span>
        {/if}
      </li>
    {/each}
  </ul>
</Collapsible>
