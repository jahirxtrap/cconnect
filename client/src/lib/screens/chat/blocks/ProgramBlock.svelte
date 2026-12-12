<script lang="ts">
  import type { ChatMessage } from "$lib/data/chatModels";
  import { slowDuration } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import type { Running } from "../activityLook";
  import { callSummary, currentStep, type RowRunning } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import NestedRows from "./NestedRows.svelte";
  import { timingsShown } from "./timings";

  interface Props {
    message: ChatMessage;
    running: Running;
    runningRow?: RowRunning | null;
    nested?: boolean;
    described?: boolean;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const {
    message,
    running,
    runningRow = null,
    nested = false,
    described = false,
    expanded = null,
    onToggle = null,
    onSharedLink,
    onSharedMenu = null,
  }: Props = $props();

  const timings = timingsShown();
  const step = $derived(nested && !message.children.length && !!message.text);
  const open = $derived(!!expanded && message.children.length > 0);
  const live = $derived(
    running === true || !runningRow ? message.children : message.children.filter((row, index) => runningRow(row, index === message.children.length - 1)),
  );
  const rows = $derived(
    !nested && !described && message.text && message.children.length ? [{ ...message, children: [] }, ...message.children] : message.children,
  );
</script>

<Collapsible
  label={step ? message.text : (message.toolName ?? t("TOOLS"))}
  icon={toolIcon(message.toolName, false)}
  preview={step ? "" : (running && !open && (message.text || currentStep(live))) || callSummary(message.children, timings())}
  previewOpen
  stat={running ? null : slowDuration(message.durationMs)}
  labelOnly={!message.children.length}
  tone={step ? "quiet" : "process"}
  {running}
  {expanded}
  {onToggle}
>
  <NestedRows {rows} {running} {runningRow} {onSharedLink} {onSharedMenu} />
</Collapsible>
