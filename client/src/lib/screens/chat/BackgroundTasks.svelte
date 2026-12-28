<script lang="ts">
  import CirclePlay from "@lucide/svelte/icons/circle-play";
  import X from "@lucide/svelte/icons/x";
  import type { BackgroundTask, LiveCalls, ScheduledPrompt } from "$lib/data/chatModels";
  import { t } from "$lib/i18n/index.svelte";
  import type { ModSurface } from "$lib/screens/mods/modSurface.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MenuWords from "$lib/ui/MenuWords.svelte";
  import PaneSection from "$lib/ui/PaneSection.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import StopIcon from "$lib/ui/StopIcon.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import {
    LIST_ROW_ACTION_CLASS,
    LIST_ROW_CLASS,
    LIST_ROW_TRAILING_CLASS,
    MENU_ICON_SIZE,
    menuIconClass,
  } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import { runningTone } from "./activityLook";
  import AgentTaskWords from "./AgentTaskWords.svelte";
  import { scheduledLabel, scheduledStat, shortLabel, taskLabel, taskStat } from "./backgroundTask";
  import HeaderListMenu from "./HeaderListMenu.svelte";
  import { runningOf } from "./toolRuns";

  interface Props {
    tasks: BackgroundTask[];
    scheduled: ScheduledPrompt[];
    calls: LiveCalls;
    mods: ModSurface;
    onSeek: (task: BackgroundTask) => void;
    onStop: (id: string) => void;
    onCancel: (id: string) => void;
  }

  interface Ending {
    action: string;
    question: string;
    run: () => void;
  }

  const { tasks, scheduled, calls, mods, onSeek, onStop, onCancel }: Props = $props();

  const TRIGGER_SIZE = 18;

  let open = $state(false);
  let ending = $state<Ending | null>(null);

  const ids = $derived(tasks.map((task) => task.id));

  const ask = (next: Ending) => {
    open = false;
    ending = next;
  };

  const askStop = (task: BackgroundTask) =>
    ask({
      action: t("STOP"),
      question: t("STOP_PROCESS_CONFIRM", shortLabel(taskLabel(task))),
      run: () => onStop(task.id),
    });

  const askCancel = (prompt: ScheduledPrompt) =>
    ask({
      action: t("DELETE"),
      question: t("DELETE_FILE_CONFIRM", shortLabel(scheduledLabel(prompt))),
      run: () => onCancel(prompt.id),
    });
</script>

{#snippet runningRows()}
  {#each tasks as task (task.id)}
    {#snippet running()}
      <StatusDot box={MENU_ICON_SIZE} loading spinnerClass={runningTone(runningOf(task.id, calls, ids))} />
    {/snippet}
    {#snippet stop()}
      <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
      <span class={LIST_ROW_TRAILING_CLASS} onclick={(event) => event.stopPropagation()}>
        <TooltipIconButton label={t("STOP")} class={LIST_ROW_ACTION_CLASS} needsServer onclick={() => askStop(task)}>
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
{/snippet}

{#snippet scheduledRows()}
  {#each scheduled as prompt (prompt.id)}
    {const Icon = $derived(toolIcon(prompt.paced ? "ScheduleWakeup" : "CronCreate", false))}
    <div class={LIST_ROW_CLASS}>
      <Icon size={MENU_ICON_SIZE} class={menuIconClass()} />
      <MenuWords text={scheduledLabel(prompt)} description={scheduledStat(prompt)} />
      <span class={LIST_ROW_TRAILING_CLASS}>
        <TooltipIconButton label={t("DELETE")} class={LIST_ROW_ACTION_CLASS} needsServer onclick={() => askCancel(prompt)}>
          <X />
        </TooltipIconButton>
      </span>
    </div>
  {/each}
{/snippet}

{#if tasks.length || scheduled.length}
  <HeaderListMenu bind:open wide label={t(tasks.length ? "RUNNING_TASKS" : "SCHEDULED_TASKS")}>
    {#snippet trigger()}
      <CirclePlay size={TRIGGER_SIZE} class={tasks.length ? "text-accent" : "text-on-surface-variant"} />
    {/snippet}
    {#if tasks.length}
      <PaneSection id="tasks_running" label={t("RUNNING_TASKS")} count={tasks.length} children={runningRows} />
    {/if}
    {#if scheduled.length}
      <PaneSection id="tasks_scheduled" label={t("SCHEDULED_TASKS")} count={scheduled.length} children={scheduledRows} />
    {/if}
  </HeaderListMenu>
{/if}

{#if ending}
  {const { action, question, run } = $derived(ending)}
  <ConfirmDialog
    title={action}
    text={question}
    confirmLabel={action}
    danger
    onConfirm={() => {
      run();
      ending = null;
    }}
    onDismiss={() => (ending = null)}
  />
{/if}
