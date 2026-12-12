<script lang="ts">
  import CirclePlay from "@lucide/svelte/icons/circle-play";
  import type { BackgroundTask } from "$lib/data/chatModels";
  import { formatDuration, formatTokens, joined } from "$lib/data/format";
  import { BACKGROUND_ACTIVITY } from "$lib/data/models";
  import { t } from "$lib/i18n/index.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import StopIcon from "$lib/ui/StopIcon.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { MENU_ICON_SIZE } from "$lib/ui/menuSurface";
  import { runningTone } from "./activityLook";
  import HeaderListMenu from "./HeaderListMenu.svelte";

  interface Props {
    tasks: BackgroundTask[];
    onSeek: (task: BackgroundTask) => void;
    onStop: (id: string) => void;
  }

  const { tasks, onSeek, onStop }: Props = $props();

  const statOf = (task: BackgroundTask): string =>
    joined(task.durationMs !== null && formatDuration(task.durationMs), task.tokens !== null && formatTokens(task.tokens));
</script>

{#snippet running()}
  <StatusDot box={MENU_ICON_SIZE} loading spinnerClass={runningTone(BACKGROUND_ACTIVITY)} />
{/snippet}

{#if tasks.length}
  <HeaderListMenu label={t("RUNNING_TASKS")} count={String(tasks.length)}>
    {#snippet trigger()}
      <CirclePlay size={18} class="text-accent" />
    {/snippet}
    {#each tasks as task (task.id)}
      {#snippet stop()}
        <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
        <span class="-my-1 -mr-1.5 flex shrink-0" onclick={(event) => event.stopPropagation()}>
          <TooltipIconButton label={t("STOP")} class="size-7" onclick={() => onStop(task.id)}>
            <StopIcon />
          </TooltipIconButton>
        </span>
      {/snippet}
      <MenuItem
        text={task.description || t("AGENT")}
        description={statOf(task)}
        leading={running}
        trailing={stop}
        onclick={() => onSeek(task)}
      />
    {/each}
  </HeaderListMenu>
{/if}
