<script lang="ts">
  import type { BackgroundTask, ChatMessage } from "$lib/data/chatModels";
  import { joined } from "$lib/data/format";
  import { BACKGROUND_ACTIVITY } from "$lib/data/models";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { WaitingIcon } from "$lib/ui/icons";
  import { toolIcon } from "$lib/ui/toolIcons";
  import { taskLabel, taskStat } from "../backgroundTask";
  import Collapsible from "./Collapsible.svelte";

  interface Props {
    scripts: ChatMessage[];
    tasks: BackgroundTask[];
    expanded: boolean;
    onToggle: () => void;
    onScript: (script: ChatMessage) => void;
    onSeek: (task: BackgroundTask) => void;
  }

  const { scripts, tasks, expanded, onToggle, onScript, onSeek }: Props = $props();

  const scriptLabel = (script: ChatMessage) => script.text || script.toolName || t("TOOLS");
</script>

<Collapsible
  label={t("STATUS_WAITING")}
  icon={WaitingIcon}
  preview={joined(
    scripts.length > 0 && plural("SCRIPTS_COUNT", scripts.length),
    tasks.length > 0 && plural("TASKS_COUNT", tasks.length),
  ) || null}
  previewOpen
  labelOnly={!scripts.length && !tasks.length}
  running={BACKGROUND_ACTIVITY}
  {expanded}
  {onToggle}
>
  <div class="flex flex-col gap-(--chat-gap-xs)">
    {#each scripts as script (script.id)}
      <Collapsible
        label={scriptLabel(script)}
        icon={toolIcon(script.toolName, false)}
        tone="quiet"
        running
        onOpen={() => onScript(script)}
      />
    {/each}
    {#each tasks as task (task.id)}
      <Collapsible
        label={taskLabel(task)}
        icon={WaitingIcon}
        stat={taskStat(task) || null}
        tone="quiet"
        running={BACKGROUND_ACTIVITY}
        onOpen={() => onSeek(task)}
      />
    {/each}
  </div>
</Collapsible>
