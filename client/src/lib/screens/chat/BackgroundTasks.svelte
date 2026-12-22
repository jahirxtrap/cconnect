<script lang="ts">
  import CirclePlay from "@lucide/svelte/icons/circle-play";
  import type { BackgroundTask, LiveCalls } from "$lib/data/chatModels";
  import { t } from "$lib/i18n/index.svelte";
  import type { ModSurface } from "$lib/screens/mods/modSurface.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import StopIcon from "$lib/ui/StopIcon.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { MENU_ICON_SIZE } from "$lib/ui/menuSurface";
  import { runningTone } from "./activityLook";
  import AgentTaskWords from "./AgentTaskWords.svelte";
  import { taskLabel, taskStat } from "./backgroundTask";
  import HeaderListMenu from "./HeaderListMenu.svelte";
  import { runningOf } from "./toolRuns";

  interface Props {
    tasks: BackgroundTask[];
    calls: LiveCalls;
    mods: ModSurface;
    onSeek: (task: BackgroundTask) => void;
    onStop: (id: string) => void;
  }

  const { tasks, calls, mods, onSeek, onStop }: Props = $props();

  const ids = $derived(tasks.map((task) => task.id));
</script>

{#if tasks.length}
  <HeaderListMenu label={t("RUNNING_TASKS")} count={String(tasks.length)}>
    {#snippet trigger()}
      <CirclePlay size={18} class="text-accent" />
    {/snippet}
    {#each tasks as task (task.id)}
      {#snippet running()}
        <StatusDot box={MENU_ICON_SIZE} loading spinnerClass={runningTone(runningOf(task.id, calls, ids))} />
      {/snippet}
      {#snippet stop()}
        <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
        <span class="-my-1 -mr-1.5 flex shrink-0" onclick={(event) => event.stopPropagation()}>
          <TooltipIconButton label={t("STOP")} class="size-7" onclick={() => onStop(task.id)}>
            <StopIcon />
          </TooltipIconButton>
        </span>
      {/snippet}
      {#snippet words()}
        {#if task.agentId}
          <AgentTaskWords {mods} agentId={task.agentId} {task} />
        {/if}
      {/snippet}
      <MenuItem
        text={taskLabel(task)}
        description={taskStat(task)}
        words={task.agentId && mods.state.surface ? words : undefined}
        leading={running}
        trailing={stop}
        onclick={() => onSeek(task)}
      />
    {/each}
  </HeaderListMenu>
{/if}
