<script lang="ts">
  import FileDiff from "@lucide/svelte/icons/file-diff";
  import type { ChatMessage } from "$lib/data/chatModels";
  import { slowDuration } from "$lib/data/format";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import type { Running } from "../activityLook";
  import { besideScript, callSummary, currentStep, rowRunning } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import { headStatusOf, type HeadAction, type HeadStatus } from "./headTones";
  import { liveCalls } from "./liveCalls";
  import NestedRows from "./NestedRows.svelte";
  import { timingsShown } from "./timings";

  interface Props {
    message: ChatMessage;
    running: Running;
    active?: boolean | null;
    nested?: boolean;
    described?: boolean;
    status?: HeadStatus | null;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const {
    message,
    running,
    active = null,
    nested = false,
    described = false,
    status = null,
    expanded = null,
    onToggle = null,
    onSharedLink,
    onSharedMenu = null,
  }: Props = $props();

  const timings = timingsShown();
  const step = $derived(nested && !message.children.length && !!message.text);
  const calls = liveCalls();
  const working = $derived(active ?? running === true);
  const runningRow = $derived(rowRunning(calls().calls, calls().backgroundIds, working));
  const live = $derived(
    running === true ? message.children : message.children.filter((row, index) => runningRow(row, index === message.children.length - 1)),
  );
  const rows = $derived(
    !nested && !described && message.text && message.children.length ? [{ ...message, children: [] }, ...message.children] : message.children,
  );
  const beside = $derived(besideScript(message.children));

  const visibility = $derived<HeadAction | null>(
    beside.length && !expanded
      ? {
          label: t("FILE_CHANGES"),
          icon: FileDiff,
          active: settings.showScriptEdits,
          run: () => (settings.showScriptEdits = !settings.showScriptEdits),
        }
      : null,
  );
</script>

{#snippet attached()}
  <NestedRows rows={beside} active={working} attached {onSharedLink} {onSharedMenu} />
{/snippet}

<Collapsible
  label={step ? message.text : (message.toolName ?? t("TOOLS"))}
  icon={toolIcon(message.toolName, false)}
  preview={step ? "" : (running && !expanded && (message.text || currentStep(live))) || callSummary(message.children, timings())}
  previewOpen
  stat={running ? null : slowDuration(message.durationMs)}
  labelOnly={!rows.length}
  tone={step ? "quiet" : "process"}
  status={status ?? headStatusOf(message.toolFailed)}
  {running}
  {expanded}
  action={visibility}
  {onToggle}
  attached={beside.length && settings.showScriptEdits ? attached : undefined}
>
  <NestedRows {rows} active={working} {onSharedLink} {onSharedMenu} />
</Collapsible>
