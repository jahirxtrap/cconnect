<script lang="ts">
  import type { ChatMessage } from "$lib/data/chatModels";
  import { slowDuration } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import { toolIcon } from "$lib/ui/toolIcons";
  import { callSummary } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import NestedRows from "./NestedRows.svelte";

  interface Props {
    message: ChatMessage;
    running: boolean;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    onSharedLink?: (url: string, filename: string) => void;
  }

  const { message, running, expanded = null, onToggle = null, onSharedLink }: Props = $props();
</script>

<Collapsible
  label={message.toolName ?? t("TOOLS")}
  icon={toolIcon(message.toolName, false)}
  preview={callSummary(message.children)}
  stat={running ? null : slowDuration(message.toolMs)}
  labelOnly={!message.children.length}
  {running}
  {expanded}
  {onToggle}
>
  <NestedRows rows={message.children} {running} {onSharedLink} />
</Collapsible>
